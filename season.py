"""In Season: one row that changes with the calendar. Christmas from late November, then the lists in seasons.json."""
import datetime as dt
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from build import HERE, find_movie, list_day, request, to_row, write_row

CACHE = HERE / "cache-season.json"
CHRISTMAS = "https://cinemeta-catalogs.strem.io/christmaspopular/catalog/movie/christmaspopular.json"


def season(day, seasons):
    """The season for a day. None means Christmas, which fills the days no list covers."""
    now = f"{day:%m-%d}"
    for s in seasons:
        a, b = s["from"], s["to"]
        if (a <= now <= b) if a <= b else (now >= a or now <= b):
            return s
    return None


def main():
    seasons = json.loads((HERE / "seasons.json").read_text("utf8"))
    day = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else list_day()
    s = season(day, seasons)
    if s is None:
        name, movies = "Christmas", [m for m in request(CHRISTMAS)["metas"] if str(m["id"]).startswith("tt")]
    else:
        name, known = s["name"], json.loads(CACHE.read_text("utf8")) if CACHE.exists() else {}

        def look(key):
            try:
                return key, known.get(key) or find_movie(key[:-5], int(key[-4:]))
            except Exception:
                return key, None

        with ThreadPoolExecutor(5) as pool:
            found = dict(pool.map(look, s["movies"]))
        print("not found:", [k for k, m in found.items() if not m], file=sys.stderr)
        movies = [m for m in found.values() if m]
        known.update({k: to_row(m, m.get("description") or "") for k, m in found.items() if m})
        CACHE.write_text(json.dumps(known, ensure_ascii=False, indent=0), "utf8")
    if len(movies) < 10:
        sys.exit("Too few movies, so the published row was left alone.")
    write_row("christmas", [to_row(m, f"{name}.\n{m.get('description') or ''}") for m in movies])
    print(day, name, len(movies), [m["name"] for m in movies[:6]])


if __name__ == "__main__":
    main()
