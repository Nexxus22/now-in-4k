"""Tonight's Picks: ten well-liked movies, one per mood, swapped every morning.

Fewer choices are easier to choose from, so the row stays short. A movie does not come back for weeks.
"""
import datetime as dt
import json
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from build import BAD_DC, CINEMETA, MARVEL, OUT, history, is_real, list_day, norm, rating, request, to_row, write_row

CACHE = OUT.parent / "cache-tonight.json"
GENRES = ["Action", "Adventure", "Animation", "Biography", "Comedy", "Crime", "Drama", "Fantasy", "History", "Horror",
          "Mystery", "Romance", "Sci-Fi", "Thriller", "War"]
MIN_RATING = 7.5
NO_REPEAT_DAYS = 120
TRIES = 8  # how many movies per mood to check for a 4K version
ENGLISH = ("United States", "United Kingdom", "Ireland", "Australia", "Canada", "New Zealand")


def minutes(m):
    found = re.match(r"(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?", str(m.get("runtime") or ""))
    return int(found.group(1) or 0) * 60 + int(found.group(2) or 0)


def year(m):
    found = re.match(r"\d{4}", str(m.get("releaseInfo") or ""))
    return int(found.group()) if found else 0


def has(*names):
    return lambda m: bool(set(names) & set(m.get("genres") or []))


def but(fits, *names):
    return lambda m: fits(m) and not has(*names)(m)


MOODS = [
    ("On the edge of your seat", but(has("Thriller"), "Comedy", "Animation", "Horror")),
    ("Big and loud", but(has("Action"), "Animation", "Biography")),
    ("Bends your brain", but(lambda m: has("Mystery")(m) or (has("Sci-Fi")(m) and has("Drama", "Thriller")(m)),
                             "Comedy", "Animation", "Family")),
    ("Something funny", but(has("Comedy"), "Drama", "Animation", "Horror", "War")),
    ("Short one, under 100 minutes", but(lambda m: 60 < minutes(m) < 100, "Animation", "Family")),
    ("Lights off", lambda m: has("Horror")(m) and rating(m) >= 7.0),
    ("True story", has("Biography")),
    ("Animated", lambda m: has("Animation")(m) and rating(m) >= 7.8),
    ("Older classic", but(lambda m: year(m) < 1996 and rating(m) >= 8, "Animation", "Family")),
    ("Oscar winner", lambda m: bool(re.search(r"Won \d+ Oscar", str(m.get("awards") or "")))),
]


def pool():
    def page(a):
        genre, skip = a
        try:
            extra = f"genre={genre}&skip={skip}" if skip else f"genre={genre}"
            return request(f"{CINEMETA}/catalog/movie/top/{extra}.json").get("metas") or []
        except Exception as e:
            print("skipped", a, type(e).__name__, file=sys.stderr)
            return []

    with ThreadPoolExecutor(4) as p:
        pages = list(p.map(page, [(g, s) for g in GENRES for s in range(0, 500, 50)]))
    out = {}
    for m in (m for pg in pages for m in pg):
        if (rating(m) >= (7.0 if has("Horror")(m) else MIN_RATING) and 1970 <= year(m) < dt.date.today().year and minutes(m) and m.get("poster")
                and str(m.get("country") or "").split(",")[0].strip() in ENGLISH
                and not has("Documentary")(m) and not MARVEL.search(norm(m["name"])) and norm(m["name"]) not in BAD_DC):
            out[m["id"]] = m
    return out


def in_4k(m, known):
    """True if a real 4K version is out. Answers are kept, because they rarely change."""
    if m["id"] not in known:
        try:
            known[m["id"]] = is_real(history(m["name"], year(m)))
        except Exception as e:
            print("could not check", m["name"], type(e).__name__, file=sys.stderr)
            return False
    return known[m["id"]]


def choose(movies, recent, day, sharp=lambda m: True):
    """Pick one movie per mood. `recent` maps movie id to the last day it was shown. `sharp` says if it is out in 4K."""
    rnd = random.Random(day)
    picks = []
    for mood, fits in MOODS:
        taken = {m["id"] for _, m in picks}
        options = [i for i, m in sorted(movies.items()) if fits(m) and i not in taken]
        # Once a mood runs out, bring back the ones shown longest ago.
        options = [i for i in options if i not in recent] or sorted(options, key=recent.get)[:5]
        if options:
            rnd.shuffle(options)
            # The first few that are out in 4K win. If none are, take the first anyway.
            best = next((i for i in options[:TRIES] if sharp(movies[i])), options[0])
            picks.append((mood, movies[best]))
    rnd.shuffle(picks)
    return picks


def main():
    today = list_day()
    cache = json.loads(CACHE.read_text("utf8")) if CACHE.exists() else {}
    if cache.get(today.isoformat()) and (OUT / "catalog/movie/tonight.json").exists() and "--force" not in sys.argv:
        print("Tonight: already picked for", today)
        return
    since = (today - dt.timedelta(days=NO_REPEAT_DAYS)).isoformat()
    known = cache.get("4k", {})
    cache = {d: v for d, v in cache.items() if since <= d < today.isoformat()}
    movies = pool()
    print("Tonight:", len(movies), "movies to pick from;", {n: sum(map(f, movies.values())) for n, f in MOODS})
    picks = choose(movies, {i: d for d, v in sorted(cache.items()) for i in v}, today.isoformat(), lambda m: in_4k(m, known))
    if len(picks) < 8:
        sys.exit("Too few movies to pick from, so the published list was left alone.")
    rows = []
    for mood, m in picks:
        if not m.get("description"):
            m = {**m, **{k: v for k, v in (request(f"{CINEMETA}/meta/movie/{m['id']}.json").get("meta") or {}).items() if v}}
        t = minutes(m)
        note = f"{mood} · {t // 60}h {t % 60:02d}m" + (" · in 4K" if known.get(m["id"]) else "")
        rows.append(to_row(m, f"{note}.\n{m.get('description') or ''}"))
        print(f"  {mood}: {m['name']} ({year(m)}) {m.get('imdbRating')} {t} min, 4K: {known.get(m['id'])}")
    write_row("tonight", rows)
    cache[today.isoformat()] = [m["id"] for _, m in picks]
    cache["4k"] = known
    CACHE.write_text(json.dumps(cache, indent=0), "utf8")


if __name__ == "__main__":
    main()
