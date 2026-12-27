"""Everything: popular movies and shows from every service in one list, for Discover.

It asks for a choice in the genre box, so Stremio keeps it off Home and only shows it in Discover.
"""
import datetime as dt
import json
import math
import re
import shutil
import sys
from itertools import zip_longest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from build import CINEMETA, HERE, OUT, rating, request, to_row

GENRES = ["Action", "Adventure", "Animation", "Biography", "Comedy", "Crime", "Drama", "Fantasy", "History", "Horror",
          "Mystery", "Romance", "Sci-Fi", "Thriller", "War", "Documentary"]
MOST = 1000  # titles in one choice, 100 to a page


def year(m):
    found = re.match(r"\d{4}", str(m.get("releaseInfo") or ""))
    return int(found[0]) if found else 0


def mix(metas):
    """Movies and shows take turns, so one kind does not bury the other."""
    films, shows = ([m for m in metas if m["type"] == k] for k in ("movie", "series"))
    return [m for pair in zip_longest(films, shows) for m in pair if m]


def pull(m):
    """Popular first, but a bad or unknown rating holds a title back."""
    r = rating(m) or 5.5
    return m["_pop"] * max(r - 4, .3) ** 2


def pool():
    def page(a):
        kind, genre, skip = a
        try:
            return kind, request(f"{CINEMETA}/catalog/{kind}/top/genre={genre}" + (f"&skip={skip}" if skip else "") + ".json").get("metas") or []
        except Exception as e:
            print("skipped", a, type(e).__name__, file=sys.stderr)
            return kind, []

    out = {}
    with ThreadPoolExecutor(5) as p:
        for kind, metas in p.map(page, [(k, g, s) for k, top in (("movie", 400), ("series", 300)) for g in GENRES for s in range(0, top, 50)]):
            for m in metas:
                if m.get("poster") and str(m["id"]).startswith("tt") and str(m.get("released") or "0")[:10] <= str(dt.date.today()):
                    out[m["id"]] = {**to_row(m, m.get("description") or ""), "type": kind, "_pop": float(m.get("popularity") or 0)}
    return list(out.values())


def main():
    made = HERE / "cache-everything.txt"  # once a week is plenty, and keeps the project small
    if made.exists() and "--now" not in sys.argv and (dt.date.today() - dt.date.fromisoformat(made.read_text().strip())).days < 7:
        return print("Everything: made on", made.read_text().strip())
    titles = pool()
    if len(titles) < 2000:
        sys.exit(f"Only {len(titles)} titles, so the published list was left alone.")
    now = dt.date.today().year
    popular = sorted(titles, key=lambda m: -pull(m))
    choices = {
        "All": mix(popular),
        "Movies": [m for m in popular if m["type"] == "movie"],
        "Shows": [m for m in popular if m["type"] == "series"],
        "New this year": mix([m for m in popular if year(m) == now]),
        # A few good votes should not beat a classic, so well-known titles get a small push.
        "Highest rated": mix(sorted((m for m in popular[:2500] if rating(m) >= 7.5), key=lambda m: -(rating(m) + .15 * math.log1p(m["_pop"])))),
    }
    seen = Counter(g for m in titles for g in m.get("genres") or [])
    choices.update({g: mix([m for m in popular if g in (m.get("genres") or [])]) for g in GENRES if seen[g] >= 60})
    folder = OUT / "catalog/all/everything"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for name, metas in choices.items():
        metas = [{k: (v[:220] if k == "description" else v) for k, v in m.items() if k not in ("_pop", "background", "logo")} for m in metas[:MOST]]
        for start in range(0, len(metas) + 1, 100):
            tail = f"&skip={start}" if start else ""
            (folder / f"genre={name}{tail}.json").write_text(json.dumps({"metas": metas[start:start + 100]}, ensure_ascii=False), "utf8")
    path = OUT / "manifest.json"
    m = json.loads(path.read_text("utf8"))
    row = next((c for c in m["catalogs"] if c["id"] == "everything"), None)
    if not row:
        row = {"type": "all", "id": "everything", "name": "Everything"}
        m["catalogs"].append(row)
    row["extra"] = [{"name": "genre", "options": list(choices), "isRequired": True}, {"name": "skip"}]
    path.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", "utf8")
    made.write_text(str(dt.date.today()))
    print("Everything:", len(titles), "titles;", {k: len(v) for k, v in choices.items()})
    print({k: [m["name"] for m in v[:9]] for k, v in list(choices.items())[:5]})


if __name__ == "__main__":
    main()
