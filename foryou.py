"""Personal rows. The lists in foryou.json are ranked elsewhere; this only picks a fresh set from them each day.

The better a title ranks, the more often it shows up. No title is in two rows on the same day.
"""
import json

from build import HERE, OUT, daily_shuffle

ROWS = [("foryou", "movie", 25), ("shows", "series", 25), ("reddit", "movie", 25), ("similar", "movie", 20), ("funny", "movie", 20), ("mind", "movie", 20),
        ("different", "movie", 20), ("scifi", "movie", 20)]  # "similar" is the dark one, "different" is by director
PLACE = {"reddit": "gems"}  # shown where the hidden gems used to be, so Home keeps its order


def main():
    lists = json.loads((HERE / "foryou.json").read_text("utf8"))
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
