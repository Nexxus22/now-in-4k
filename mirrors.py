"""Rows from other public Stremio addons, kept in the same order, so posters.py can put ratings on them.

Christmas Movies is Stremio's own list. The Marvel rows are from the Marvel Chronological addon.
"""
import json
import sys

from build import OUT, request, write_row

MARVEL = "https://marvel-chrono-addon.houssam20.workers.dev/catalog/movie/{}.json"
ROWS = [("christmas", "https://cinemeta-catalogs.strem.io/christmaspopular/catalog/movie/christmaspopular.json"),
        *((f"marvel-{k}", MARVEL.format(k)) for k in ("mcu", "defenders", "xmen", "sony", "classic"))]
KEEP = ("id", "type", "name", "poster", "background", "logo", "releaseInfo", "runtime", "imdbRating", "genres", "description")


def main():
    failed = False
    for name, url in ROWS:
        try:
            metas = [{**{k: m[k] for k in KEEP if m.get(k)}, "posterShape": "poster"} for m in request(url).get("metas") or [] if str(m.get("id")).startswith("tt")]
        except Exception as e:
            metas = []
            print("could not read", name, type(e).__name__, file=sys.stderr)
        if len(metas) < 5:
            failed = True
            print("kept the old", name, file=sys.stderr)
            continue
        write_row(name, metas)
        print(name, len(metas))
    if failed:
        sys.exit("At least one row was left alone.")


if __name__ == "__main__":
    main()
