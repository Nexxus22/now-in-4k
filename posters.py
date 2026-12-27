"""Swap the posters in every row for ones with IMDb, Metacritic and Rotten Tomatoes scores on them.

Uses the free, shared tier of RatingPosterDB (https://ratingposterdb.com/examples/). A title it does not have keeps its
normal poster. Runs last, after the rows are made.
"""
import datetime as dt
import json
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from build import HERE, OUT

URL = "https://api.ratingposterdb.com/t0-free-rpdb-rounded-blocks/imdb/poster-default/{}.jpg"
CACHE = HERE / "cache-posters.json"
AT_ONCE = 1200  # new titles to ask about in one run, to go easy on a free service
RETRY_DAYS = 3  # ask again this often about titles it did not have


def has_poster(imdb):
    try:
        ask = urllib.request.Request(URL.format(imdb), headers={"User-Agent": "Mozilla/5.0 (now-in-4k)"}, method="HEAD")
        with urllib.request.urlopen(ask, timeout=20) as r:
            return r.status == 200 and r.headers.get("Content-Type", "").startswith("image/") and "ratingposterdb" in r.url
    except urllib.error.HTTPError as e:
        return False if e.code == 404 else None
    except Exception:
        return None  # no answer is not the same as no poster


def save(path, text):
    """Write next to the file, then swap, so stopping halfway never leaves half a file."""
    new = path.with_suffix(".new")
    new.write_text(text, "utf8")
    new.replace(path)


def main():
    today = dt.date.today()
    known = json.loads(CACHE.read_text("utf8")) if CACHE.exists() else {}  # id -> True, or the day it was missing
    files = {}
    for f in (OUT / "catalog").rglob("*.json"):
        try:
            files[f] = json.loads(f.read_text("utf8"))
        except ValueError:
            print("unreadable, left alone:", f.name, file=sys.stderr)
    big = lambda f: "everything" in f.parts
    page = lambda f: int(f.stem.split("skip=")[1]) if "skip=" in f.stem else 0
    order = sorted(files, key=lambda f: (big(f), page(f)))  # rows on Home first, then the first pages of the big list
    ids = dict.fromkeys(m["id"] for f in order for m in files[f]["metas"] if m["id"].startswith("tt"))
    ask = [i for i in ids if known.get(i) is not True and (i not in known or (today - dt.date.fromisoformat(known[i])).days >= RETRY_DAYS)][:AT_ONCE]
    with ThreadPoolExecutor(4) as pool:
        for i, ok in zip(ask, pool.map(has_poster, ask)):
            if ok is not None:
                known[i] = True if ok else str(today)
    done = 0
    for f, j in files.items():
        for m in j["metas"]:
            if known.get(m["id"]) is True:
                m["poster"] = URL.format(m["id"])
                done += 1
        save(f, json.dumps(j, ensure_ascii=False, indent=None if big(f) else 1))
    save(CACHE, json.dumps(dict(sorted(known.items())), indent=0))
    print(f"Rating posters: {done} tiles, {sum(known.get(i) is True for i in ids)} of {len(ids)} titles")
    if ids and not any(known.get(i) is True for i in ids):
        sys.exit("No rating posters at all, something is wrong.")


if __name__ == "__main__":
    main()
