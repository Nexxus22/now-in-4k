"""Personal rows. The lists in foryou.json are ranked elsewhere; this only picks a fresh set from them each day.

The better a title ranks, the more often it shows up. No title is in two rows on the same day.
"""
import json
import re

from build import HERE, OUT, daily_shuffle

ROWS = [("foryou", "movie", 25), ("shows", "series", 25), ("reddit", "movie", 25), ("similar", "movie", 20), ("funny", "movie", 20), ("mind", "movie", 20),
        ("different", "movie", 20), ("scifi", "movie", 20), ("short", "movie", 20)]  # "similar" is the dark one, "different" is by director
PLACE = {"reddit": "gems"}  # shown where the hidden gems used to be, so Home keeps its order

SHORT = ("foryou", "similar", "different", "funny", "mind", "scifi")  # lists the short movies come from


def minutes(m):
    found = re.match(r"(\d+) min", m.get("runtime") or "")
    return int(found[1]) if found else 0


def short_movies(lists):
    """Under 100 Minutes: the short ones from the other lists, best placed first, with the length on top."""
    found = {}
    for name in SHORT:
        for n, m in enumerate(lists[name]):
            if 60 <= minutes(m) < 100 and (m["id"] not in found or n < found[m["id"]][0]):
                found[m["id"]] = n, m
    return [{**m, "description": f"{minutes(m)} minutes.\n{m.get('description') or ''}".strip()}
            for n, m in sorted(found.values(), key=lambda x: x[0])]


def main():
    lists = json.loads((HERE / "foryou.json").read_text("utf8"))
    lists["short"] = short_movies(lists)
    used = set()
    for name, kind, size in ROWS:
        rank = {m["id"]: n for n, m in enumerate(lists[name])}
        order = daily_shuffle([m for m in lists[name] if m["id"] not in used], lambda m: 100 / (rank[m["id"]] + 8), name)[:size]
        used.update(m["id"] for m in order)
        folder = OUT / "catalog" / kind
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{PLACE.get(name, name)}.json").write_text(json.dumps({"metas": order}, ensure_ascii=False, indent=1), "utf8")
        print(f"{name}: {len(order)} of {len(lists[name])}:", ", ".join(m["name"] for m in order[:8]))


if __name__ == "__main__":
    main()
