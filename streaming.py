"""Popular on Streaming: what is in the daily US Top 10 on each big streaming service right now.

The Top 10 lists come from the public TOP X addon (https://topx.stremio-italia.eu). Names and details come from Cinemeta.
The row itself mixes the services. The genre box shows one service's own Top 10, untouched.
Popular Movies and Popular Shows add all the services up: a high spot on a big service counts most, and so does being looked up a lot.
"""
import json
import math
import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest

from build import CINEMETA, OUT, request, to_row

TOP = "https://topx.stremio-italia.eu/catalog/{1}/tx.us.{0}.{1}.json"
# "+" is trouble in web addresses, so the names are written out.
SERVICES = {"Netflix": "netflix", "Prime Video": "amazon-prime", "HBO Max": "hbo-max", "Disney Plus": "disney", "Hulu": "hulu",
            "Apple TV": "apple-tv", "Paramount Plus": "paramount-plus", "Peacock": "peacock"}
# Rough US audience size next to Netflix. These are estimates, not measured numbers.
SIZE = {"Netflix": 1, "Prime Video": .8, "Disney Plus": .6, "Hulu": .55, "HBO Max": .55, "Paramount Plus": .45, "Peacock": .4, "Apple TV": .3}
LENGTH = 20     # titles in Popular Movies and in Popular Shows
KNOWN = 0.3     # below this Cinemeta popularity almost nobody is looking it up
DEPTH = 5       # how far down each Top 10 the mixed row goes
MOST = 50
FEWEST = 20     # fewer than this means the source broke, so keep the old list
NOT_A_NIGHT_IN = {"Reality-TV", "Talk-Show", "News", "Game-Show", "Reality", "Talk"}  # left out of the mixed row only
NOT_THESE = {"tt0056758", "tt0088526"}  # daily soaps with thousands of episodes


def read(a):
    service, kind = a
    try:
        metas = request(TOP.format(SERVICES[service], kind)).get("metas") or []
        return a, [m["id"] for m in metas if re.fullmatch(r"tt\d+", str(m.get("id")))][:10]
    except Exception as e:
        print("could not read", a, type(e).__name__, file=sys.stderr)
        return a, []


def details(a):
    imdb, kind = a
    try:
        m = request(f"{CINEMETA}/meta/{kind}/{imdb}.json").get("meta") or {}
        return imdb, m if m.get("name") and m.get("poster") else None
    except Exception:
        return imdb, None


def family(name):
    """Harry Potter 1 to 8 all chart at once. Their shared first two words let the row show just one movie (and one show)."""
    words = re.sub(r"[^a-z0-9 ]", "", re.sub(r"^(the|a|an) ", "", name.lower().split(":")[0])).split()
    return " ".join(words[:2]) if len(words) > 2 else " ".join(w for w in words if not w.isdigit())


def popular(kind, tops, known):
    """Every service's Top 10 added up into one list, biggest first, one title per franchise."""
    points, best = {}, {}
    for service in SERVICES:
        for m in tops[service, kind]:
            rank = int(re.match(r"Number (\d+)", m["description"])[1])
            points[m["id"]] = points.get(m["id"], 0) + SIZE[service] * (11 - rank) / 10
            if m["id"] not in best or rank < best[m["id"]][0]:
                best[m["id"]] = rank, m
    fame = {i: float(known[i].get("popularity") or 0) for i in points}
    row, seen = [], set()
    for i in sorted(points, key=lambda i: points[i] * (1 + math.log1p(fame[i])), reverse=True):
        m = best[i][1]
        if fame[i] < KNOWN or i in NOT_THESE or family(m["name"]) in seen or NOT_A_NIGHT_IN & set(m.get("genres") or []):
            continue
        seen.add(family(m["name"]))
        row.append(m)
    return row[:LENGTH]


def main():
    with ThreadPoolExecutor(3) as pool:
        lists = dict(pool.map(read, [(s, k) for s in SERVICES for k in ("movie", "series")]))
        known = dict(pool.map(details, {(i, k): 0 for (_, k), ids in lists.items() for i in ids}))

    def row(imdb, service, kind, rank):
        m = known[imdb]
        what = "movie" if kind == "movie" else "show"
        note = f"Number {rank} {what} on {service} in the US.\n\n{m.get('description') or ''}".strip()
        return {**to_row(m, note), "type": kind}

    tops = {a: [row(i, *a, n) for n, i in enumerate(ids, 1) if known.get(i)] for a, ids in lists.items()}
    mixed, seen = [], set()
    for rank in range(DEPTH):
        for kind in ("movie", "series"):
            for service in SERVICES:
                top = tops[service, kind]
                if rank < len(top) and top[rank]["id"] not in NOT_THESE and top[rank]["id"] not in seen and (kind, family(top[rank]["name"])) not in seen and not NOT_A_NIGHT_IN & set(top[rank].get("genres") or []):
                    seen |= {top[rank]["id"], (kind, family(top[rank]["name"]))}
                    mixed.append(top[rank])
    films, shows = ([m for m in mixed if m["type"] == k] for k in ("movie", "series"))
    mixed = [m for pair in zip_longest(films, shows) for m in pair if m][:MOST]
    if len(mixed) < FEWEST:
        sys.exit(f"Only {len(mixed)} titles, so the published list was left alone.")

    base = OUT / "catalog/all"
    folder = base / "streaming"
    folder.mkdir(parents=True, exist_ok=True)
    save = lambda path, metas: path.write_text(json.dumps({"metas": metas}, ensure_ascii=False, indent=1), "utf8")
    save(base / "streaming.json", mixed)
    for service in SERVICES:
        both = [m for pair in zip_longest(tops[service, "movie"], tops[service, "series"]) for m in pair if m]
        if both or not (folder / f"genre={service}.json").exists():
            save(folder / f"genre={service}.json", both)
    for kind, name in (("movie", "popular-movies"), ("series", "popular-shows")):
        best = popular(kind, tops, known)
        if len(best) >= LENGTH // 2:
            (OUT / "catalog" / kind).mkdir(parents=True, exist_ok=True)
            save(OUT / f"catalog/{kind}/{name}.json", best)
        print(name, len(best), [m["name"] for m in best])
    print("Popular on Streaming:", len(mixed), [m["name"] for m in mixed])
    print({s: len(tops[s, "movie"]) + len(tops[s, "series"]) for s in SERVICES})


if __name__ == "__main__":
    main()
