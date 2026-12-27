"""Movie Series: whole movie series on one page. When a movie ends, Stremio starts the next one.

Stremio plays the next video on a page by itself, which is normally only used for episodes. A page that lists
movies gets the same treatment, so a series of movies plays like a season.
"""
import datetime as dt
import json
import re
import shutil
import sys
import urllib.parse
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from build import CINEMETA, HERE, OUT, daily_shuffle, find_movie, history, is_real, norm, rating, request, to_row, write_row

LIST = HERE / "marathons.json"
SERIES = HERE / "series.json"  # made by series.py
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
        "id": slug, "name": name, "releaseInfo": f"{min(years)}-{max(years)}",
    }
    tile.pop("runtime", None)  # Stremio would show it on every movie; the total is in the description
    tile.pop("imdbRating", None)  # that is the first movie's rating; show the average of the series instead
    rated = [float(m["imdbRating"]) for m in movies if re.fullmatch(r"\d+(\.\d+)?", str(m.get("imdbRating") or ""))]
    if rated:
        tile["imdbRating"] = f"{sum(rated) / len(rated):.1f}"
    videos = [{
        "id": m["id"], "title": m["name"] + (f" · ★ {m['imdbRating']}" if m.get("imdbRating") else ""), "season": 1, "episode": n, "released": m.get("released"),
        "thumbnail": m.get("background") or m.get("poster"), "overview": (f"{minutes(m) // 60}h {minutes(m) % 60:02d}m. " if minutes(m) else "") + (m.get("description") or ""),
    } for n, m in enumerate(movies, 1)]
    drawn = OUT / f"posters/{slug}.jpg"  # made by series_posters.py, with the average scores on it
    if drawn.exists():
        tile["poster"] = f"https://nexxus22.github.io/now-in-4k/posters/{slug}.jpg?v={zlib.crc32(drawn.read_bytes()):x}"
    # One tap on a movie's name opens its own page: same series on the side, but its own art, rating and length.
    jump = [{"name": m["name"], "category": "Movies", "url": f"stremio:///detail/movie/{slug}--{n}/{m['id']}"} for n, m in enumerate(movies, 1)]
    pages = {slug: {**tile, "videos": videos, "links": badge(tile.get("imdbRating"), first["id"]) + jump + genre_links(tile)}}
    for n, m in enumerate(movies, 1):
        own = {**to_row(m, m.get("description") or ""), "id": f"{slug}--{n}"}
        pages[own["id"]] = {**own, "videos": videos, "links": badge(m.get("imdbRating"), m["id"]) + jump + genre_links(own)}
    return tile, pages


def badge(score, imdb):
    """Stremio only shows the IMDb badge when it comes with a link to IMDb."""
    return [{"name": score, "category": "imdb", "url": f"https://imdb.com/title/{imdb}"}] if score else []


def genre_links(m):
    here = urllib.parse.quote("https://nexxus22.github.io/now-in-4k/manifest.json", safe="")
    return [{"name": g, "category": "Genres", "url": f"stremio:///discover/{here}/movie/marathon?genre={urllib.parse.quote(g)}"} for g in m.get("genres") or []]


def all_series(wanted, movies, known):
    """The hand-picked series first, then every other one from series.json that is not already covered."""
    chosen, covered, slugs = [], set(), set()

    def add(name, keys, picked, fame):
        found = [movies[k] for k in keys if k in movies and is_out(k, movies[k], known)]
        found = [m for m in found if minutes(m) >= 40 or not m.get("runtime")]  # no shorts
        seen = set()
        found = [m for m in found if not (m["id"] in seen or seen.add(m["id"]))]
        if len(found) < 2:
            return print("too few movies:", name, file=sys.stderr) if picked else None
        tile, meta = page(name, found)
        if tile["id"] in slugs:  # two series with one name, like the three Spider-Men
            year = str(found[0].get("releaseInfo") or "")[:4]
            tile, meta = page(f"{name} ({year})", found)
        if tile["id"] in slugs:
            return None
        slugs.add(tile["id"])
        covered.update(m["id"] for m in found)
        chosen.append({"tile": tile, "pages": meta, "picked": picked, "fame": fame, "score": sum(map(rating, found)) / len(found)})

    for name, keys in wanted.items():
        add(name, keys, True, 0)
    extra = json.loads(SERIES.read_text("utf8"))["series"] if SERIES.exists() else []
    for s in sorted(extra, key=lambda s: -len(s["movies"])):  # biggest first, so "X-Men" wins over "X-Men trilogy"
        ids = [k.split()[0] for k in s["movies"]]
        if sum(i in covered for i in ids) * 2 >= len(ids):
            continue
        add(s["name"], s["movies"], False, s["fame"])
    return chosen


def write_pages(tiles):
    """Stremio asks for 100 at a time, and for one genre at a time in Discover."""
    folder = OUT / "catalog/movie/marathon"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    genres = Counter(g for t in tiles for g in t.get("genres") or [])
    options = sorted(g for g, n in genres.items() if n >= 5)

    def put(name, metas):
        (folder / f"{name}.json").write_text(json.dumps({"metas": metas}, ensure_ascii=False, indent=1), "utf8")

    write_row("marathon", tiles[:100])
    for start in range(100, len(tiles) + 100, 100):
        put(f"skip={start}", tiles[start:start + 100])
    for g in options:
        some = [t for t in tiles if g in (t.get("genres") or [])]
        put(f"genre={g}", some[:100])
        for start in range(100, len(some) + 100, 100):
            put(f"genre={g}&skip={start}", some[start:start + 100])
    manifest = OUT / "manifest.json"
    m = json.loads(manifest.read_text("utf8"))
    row = next(c for c in m["catalogs"] if c["id"] == "marathon")
    row["extra"] = [{"name": "genre", "options": options}, {"name": "skip"}]
    manifest.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", "utf8")


def main():
    wanted = json.loads(LIST.read_text("utf8"))
    extra = json.loads(SERIES.read_text("utf8"))["series"] if SERIES.exists() else []
    cache = json.loads(CACHE.read_text("utf8")) if CACHE.exists() else {"movies": {}, "out": []}
    movies, known = cache["movies"], cache["out"]
    missing = [k for keys in [*wanted.values(), *(s["movies"] for s in extra)] for k in keys if k not in movies]

    def safe(key):
        try:
            return key, look(key)
        except Exception as e:
            print("skipped", key, type(e).__name__, file=sys.stderr)
            return key, None

    with ThreadPoolExecutor(8) as pool:
        for key, m in pool.map(safe, dict.fromkeys(missing)):
            if m and m.get("name"):
                movies[key] = m
    CACHE.write_text(json.dumps({"movies": movies, "out": known}, ensure_ascii=False, indent=0), "utf8")
    chosen = all_series(wanted, movies, known)
    if len(chosen) < 30:
        sys.exit("Too few series found, so the published list was left alone.")
    folder = OUT / "meta/movie"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("n4k-*.json"):
        old.unlink()
    for s in chosen:
        for name, meta in s["pages"].items():
            (folder / f"{name}.json").write_text(json.dumps({"meta": meta}, ensure_ascii=False), "utf8")
    picked = [s for s in chosen if s["picked"]]
    rest = sorted((s for s in chosen if not s["picked"]), key=lambda s: -s["fame"])
    score = {s["tile"]["id"]: s["score"] for s in picked}
    write_pages(daily_shuffle([s["tile"] for s in picked], lambda t: score[t["id"]], "marathon") + [s["tile"] for s in rest])
    CACHE.write_text(json.dumps({"movies": movies, "out": known}, ensure_ascii=False, indent=0), "utf8")
    print("Movie Series:", len(chosen), "series,", sum(len(s["pages"]) - 1 for s in chosen), "movies")


if __name__ == "__main__":
    main()
