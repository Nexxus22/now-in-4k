"""Now in Theaters: new movies playing in US cinemas that are not out at home yet, biggest first.

Release dates come from Wikipedia's lists of American films (CC BY-SA). Details come from Cinemeta.
Runs after Now in 4K and Popular on Streaming, because anything in those rows is already out at home.
"""
import datetime as dt
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from build import MIN_ITEMS, OUT, find_movie, rating, request, to_row, write_row

WIKI = "https://en.wikipedia.org/w/api.php?action=parse&page=List_of_American_films_of_{}&prop=wikitext&format=json&formatversion=2&redirects=1"
DAYS = 45              # about how long a movie stays in cinemas
MIN_POPULARITY = 0.4   # hides movies nobody has heard of
BIG = re.compile(r"paramount pictures|universal pictures|columbia pictures|warner bros|walt disney|marvel|pixar|20th century", re.I)  # always shown
KNOWN = re.compile(r"a24|neon|focus features|searchlight|lionsgate|sony pictures", re.I)  # shown if well rated
GOOD = 6.5             # a movie with no popularity score yet needs at least this IMDb rating
SKIP = {"Clarissa"}    # listed for December 18, 2026 but really opens in January
MAX_ITEMS = 25
STREAMING = re.compile(r"netflix|amazon|apple (tv|original|studios)|prime video|hulu|peacock|disney\+|paramount\+|hbo max|tubi|shudder|roku", re.I)
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()  # three letters, because the lists have typos ("Decmber")


def plain(text):
    text = re.sub(r"<ref.*?(</ref>|/>)|<!--.*?-->", "", text, flags=re.S)
    return re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text).replace("'''", "").replace("''", "").strip()


def releases(year):
    """Every (day, title, studios) in one year's list."""
    text = request(WIKI.format(year))["parse"]["wikitext"]
    month = day = None
    for line in text.splitlines():
        if found := re.search(r'aria-label="(\w+)"', line):
            short = found[1][:3].lower()
            month, day = MONTHS.index(short) + 1 if short in MONTHS else None, None
        if found := re.match(r"[|!][^|]*\|\s*'''(\d{1,2})'''\s*$", line):
            day = int(found[1])
        if found := re.match(r"\|(?:[^|'\[]*\|)?\s*(''.+?'')\s*\|\|\s*(.*?)\s*\|\|", line):
            if month and day:
                try:
                    yield dt.date(year, month, day), plain(found[1]), plain(found[2])
                except ValueError:
                    pass


def at_home():
    ids = set()
    for name in ("movie/now-in-4k", "all/streaming", "movie/popular-movies"):
        f = OUT / f"catalog/{name}.json"
        if f.exists():
            ids |= {m["id"] for m in json.loads(f.read_text("utf8"))["metas"]}
    return ids


def main():
    today = dt.date.today()
    start = today - dt.timedelta(days=DAYS)
    new = {}
    for year in sorted({start.year, today.year}):
        for day, title, studios in releases(year):
            if start <= day <= today and title not in SKIP and not STREAMING.search(studios):
                new.setdefault(title, (day, studios))

    def look(a):
        try:
            return a, find_movie(a[0], a[1][0].year)
        except Exception as e:
            print("skipped", a[0], type(e).__name__, file=sys.stderr)
            return a, None

    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(look, new.items()))
    print("not matched:", [a[0] for a, m in found if not m])
    home = at_home()
    movies = {m["id"]: (m, day) for (_, (day, studios)), m in found if m and m.get("poster") and m["id"] not in home
              and ((m.get("popularity") or 0) >= MIN_POPULARITY or BIG.search(studios)
                   or (m.get("popularity") is None and KNOWN.search(studios) and rating(m) >= GOOD))}
    best = sorted(movies.values(), key=lambda x: x[0].get("popularity") or 0, reverse=True)[:MAX_ITEMS]
    for m, day in best:
        print(day, m["id"], m["name"], round(m.get("popularity") or 0, 2))
    print(f"{len(new)} cinema releases, {len(best)} made the row")
    if len(best) < MIN_ITEMS:
        sys.exit("Too few movies found, so the published list was left alone.")
    write_row("theaters", [to_row(m, f"In theaters since {day:%b} {day.day}.\n" + (m.get("description") or "")) for m, day in best])


if __name__ == "__main__":
    main()
