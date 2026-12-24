"""Crime & Thrillers: well rated crime shows and movies taking turns, in a new order every day."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from build import BAD_DC, CINEMETA, MARVEL, OUT, daily_shuffle, norm, rating, request
from tonight import ENGLISH, has, year

GENRES = ("Crime", "Thriller", "Mystery")
RULES = {  # lowest rating, first year
    "movie": (7.6, 1990),
    "series": (8.0, 2005),
}
ITEMS = 60


def load(kind):
    lowest, first = RULES[kind]

    def page(a):
        genre, skip = a
        extra = f"genre={genre}&skip={skip}" if skip else f"genre={genre}"
        try:
            return request(f"{CINEMETA}/catalog/{kind}/top/{extra}.json").get("metas") or []
        except Exception as e:
            print("skipped", kind, a, type(e).__name__, file=sys.stderr)
            return []

    with ThreadPoolExecutor(4) as pool:
        pages = list(pool.map(page, [(g, s) for g in GENRES for s in range(0, 400, 50)]))
    found = {m["id"]: m for p in pages for m in p}
    good = [
        m for m in found.values()
        if rating(m) >= lowest and year(m) >= first and m.get("poster")
        and has("Crime", "Thriller")(m) and not has("Animation", "Family", "Comedy", "Reality-TV", "Documentary", "Talk-Show")(m)
        and str(m.get("country") or "").split(",")[0].strip() in ENGLISH
        and not MARVEL.search(norm(m["name"])) and norm(m["name"]) not in BAD_DC
    ]
    print(f"Crime: {len(good)} of {len(found)} {kind} titles fit")
    good.sort(key=lambda m: m["id"])  # same starting order every time, so the day alone decides
    return daily_shuffle(good, lambda m: m.get("popularity") or 0, kind)


def main():
    shows, movies = load("series"), load("movie")
    if len(shows) < 10 or len(movies) < 20:
        sys.exit("Too few titles found, so the published list was left alone.")
    mixed = [m for pair in zip(shows, movies) for m in pair][:ITEMS]
    keep = ("id", "type", "name", "poster", "background", "logo", "releaseInfo", "runtime", "imdbRating", "genres", "description")
    metas = [{**{k: m[k] for k in keep if m.get(k)}, "posterShape": "poster"} for m in mixed]
    (OUT / "catalog/all").mkdir(parents=True, exist_ok=True)
    (OUT / "catalog/all/crime.json").write_text(json.dumps({"metas": metas}, ensure_ascii=False, indent=1), "utf8")
    print(", ".join(f"{m['name']} {m.get('imdbRating')}{'*' if m['type'] == 'series' else ''}" for m in metas))


if __name__ == "__main__":
    main()
