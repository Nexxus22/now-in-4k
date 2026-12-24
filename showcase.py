"""Shows Off Your TV: the movies picked most often on "best looking 4K disc" lists.

showcase.json holds how many of ten review sites and forums named each movie for its picture:
HD Report, TechRadar, Tom's Guide, Reviewed, Digital Trends, ecoustics, CE Pro, ScreenRant, SlashFilm and DVD Talk.
Movies that are already in the IMAX row are left out.
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from build import CINEMETA, HERE, OUT, daily_shuffle, request, to_row, write_row


def main():
    picks = json.loads((HERE / "showcase.json").read_text("utf8"))
    imax = {m["id"] for m in json.loads((OUT / "catalog/movie/imax.json").read_text("utf8"))["metas"]}
    picks = [p for p in picks if p["id"] not in imax]

    def look(p):
        try:
            return p, request(f"{CINEMETA}/meta/movie/{p['id']}.json").get("meta") or {}
        except Exception as e:
            print("skipped", p["name"], type(e).__name__, file=sys.stderr)
            return p, {}

    with ThreadPoolExecutor(4) as pool:
        full = [(p, m) for p, m in pool.map(look, picks) if m.get("poster")]
    print(f"Showcase: {len(full)} of {len(picks)} movies")
    if len(full) < 20:
        sys.exit("Too few movies loaded, so the published list was left alone.")
    rows = []
    for p, m in daily_shuffle(full, lambda x: x[0]["sites"], "showcase"):
        why = f"One of the best looking 4K movies · named by {p['sites']} review sites" if p["sites"] > 1 else "Reference quality picture in 4K"
        rows.append(to_row(m, why + ".\n" + (m.get("description") or "")))
    write_row("showcase", rows)


if __name__ == "__main__":
    main()
