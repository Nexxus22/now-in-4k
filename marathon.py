"""Movie Marathons: whole movie series on one page. When a movie ends, Stremio starts the next one.

Stremio plays the next video on a page by itself, which is normally only used for episodes. A page that lists
movies gets the same treatment, so a series of movies plays like a season.
"""
import datetime as dt
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from build import CINEMETA, HERE, OUT, daily_shuffle, find_movie, history, is_real, norm, rating, request, to_row, write_row

LIST = HERE / "marathons.json"
CACHE = HERE / "cache-marathon.json"
KEEP = ("id", "name", "poster", "background", "logo", "releaseInfo", "released", "runtime", "imdbRating", "genres", "description")
WAIT_DAYS = 100  # a movie newer than this only joins once a real 4K version is out, so nobody rolls into a cam rip


def minutes(m):
    found = re.match(r"(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?", str(m.get("runtime") or ""))
    return int(found.group(1) or 0) * 60 + int(found.group(2) or 0)


def split(key):
    imdb, title, year = re.fullmatch(r"(?:(tt\d+) )?(.+) (\d{4})", key).groups()
    return imdb, title, int(year)


def look(key):
    """An entry is "Name Year", or "tt123 Name Year" when the name alone finds nothing or the wrong movie."""
    imdb, title, year = split(key)
    m = request(f"{CINEMETA}/meta/movie/{imdb}.json").get("meta") if imdb else find_movie(title, year)
    if not m:
        return None
    # The search and the full page can spell a name differently. The full page has the runtime and the date.
    return {k: m[k] for k in KEEP if m.get(k)}


def is_out(key, m, known):
    released = str(m.get("released") or "")[:10]
    if released and (dt.date.today() - dt.date.fromisoformat(released)).days > WAIT_DAYS:
        return True
    if key not in known:
        _, title, year = split(key)
        try:
            if not is_real(history(title, year)):
                return False
        except Exception as e:
            print("could not check", key, type(e).__name__, file=sys.stderr)
            return False
        known.append(key)
    return True


def page(name, movies):
    """One Stremio page for a whole series, and its tile for the row."""
    total = sum(map(minutes, movies))
    years = [str(m.get("releaseInfo") or "")[:4] for m in movies]
    length = f"{len(movies)} movies · {total // 60}h {total % 60:02d}m in total"
    first = movies[0]
    slug = "n4k-" + norm(name).replace(" ", "-")
    tile = {
        **to_row(first, f"{length}. When one ends, the next one starts.\n" + ", ".join(m["name"] for m in movies) + "."),
        "id": slug, "name": name, "releaseInfo": f"{min(years)}-{max(years)}", "runtime": f"{total} min",
    }
    tile.pop("imdbRating", None)  # that would be the first movie's rating, not the series's
    videos = [{
        "id": m["id"], "title": m["name"], "season": 1, "episode": n, "released": m.get("released"),
        "thumbnail": m.get("background") or m.get("poster"), "overview": m.get("description") or "",
    } for n, m in enumerate(movies, 1)]
    return tile, {**tile, "videos": videos}


def main():
    wanted = json.loads(LIST.read_text("utf8"))
    cache = json.loads(CACHE.read_text("utf8")) if CACHE.exists() else {"movies": {}, "out": []}
    movies, known = cache["movies"], cache["out"]
    missing = [k for keys in wanted.values() for k in keys if k not in movies]

    def safe(key):
        try:
            return key, look(key)
        except Exception as e:
            print("skipped", key, type(e).__name__, file=sys.stderr)
            return key, None

    with ThreadPoolExecutor(6) as pool:
        for key, m in pool.map(safe, missing):
            if m:
                movies[key] = m
            else:
                print("not found:", key, file=sys.stderr)
    tiles, score = [], {}
    folder = OUT / "meta/movie"
    folder.mkdir(parents=True, exist_ok=True)
    for name, keys in wanted.items():
        found = [movies[k] for k in keys if k in movies and is_out(k, movies[k], known)]
        if len(found) < 2:
            print("too few movies:", name, file=sys.stderr)
            continue
        tile, meta = page(name, found)
        tiles.append(tile)
        score[tile["id"]] = sum(map(rating, found)) / len(found)
        (folder / f"{tile['id']}.json").write_text(json.dumps({"meta": meta}, ensure_ascii=False, indent=1), "utf8")
        if len(found) < len(keys):
            print(f"  {name}: left out", [k for k in keys if movies.get(k) not in found])
    if len(tiles) < 30:
        sys.exit("Too few series found, so the published list was left alone.")
    write_row("marathon", daily_shuffle(tiles, lambda t: score[t["id"]], "marathon"))
    CACHE.write_text(json.dumps({"movies": movies, "out": known}, ensure_ascii=False, indent=0), "utf8")
    print("Marathons:", len(tiles), "series,", sum(len(json.loads(p.read_text("utf8"))["meta"]["videos"]) for p in folder.glob("n4k-*.json")), "movies")


if __name__ == "__main__":
    main()
