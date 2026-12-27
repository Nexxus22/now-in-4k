"""Posters for whole movie series, with the average score of all their movies along the bottom.

Runs on a computer with ffmpeg, not on GitHub. Scores: IMDb from Cinemeta, Rotten Tomatoes and Metacritic from Wikidata's
open data. A score is the plain average of the movies, each counting the same. It is left out when less than 60% of the
movies have one, because then it would not speak for the series.
"""
import hashlib
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from build import HERE, OUT

FOLDER = OUT / "posters"
SCORES = HERE / "cache-scores.json"
MADE = HERE / "cache-series-posters.json"
FONT = "C\\:/Windows/Fonts/arial.ttf"
W, H, SIZE = 580, 859, 40
EM = {".": .278, "/": .278, "%": .889}
STYLE = 4  # raise this to draw them all again
QUIET = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}


def get(url, data=None):
    ask = urllib.request.Request(url, data=data, headers={"User-Agent": "movie-series-list/1.0 (script)"})
    return urllib.request.urlopen(ask, timeout=80).read()


def fetch_scores(ids):
    query = ("SELECT ?i ?by ?s WHERE { VALUES ?i {" + " ".join(f'"{i}"' for i in ids) + "} ?f wdt:P345 ?i ; p:P444 ?st . "
             "?st ps:P444 ?s ; pq:P447 ?by . FILTER(?by IN (wd:Q105584, wd:Q150248)) }")
    body = urllib.parse.urlencode({"query": query, "format": "json"}).encode()
    out = {"rt": {}, "mc": {}}
    for x in json.loads(get("https://query.wikidata.org/sparql", body))["results"]["bindings"]:
        imdb, by, s = x["i"]["value"], x["by"]["value"], x["s"]["value"]
        if by.endswith("Q105584") and (m := re.fullmatch(r"(\d{1,3})\s*%", s)):
            out["rt"][imdb] = int(m[1])
        elif by.endswith("Q150248") and (m := re.fullmatch(r"(\d{1,3})\s*/\s*100", s)):
            out["mc"][imdb] = int(m[1])
    return out


def average(values, total):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values and len(values) >= .6 * total else None


def draw(job):
    """Rounded pills, the same shape and place as the ones RatingPosterDB draws."""
    name, art, items = job
    try:
        wide = [round(81 + sum(EM.get(c, .556) for c in t) * SIZE) for k, t in items]
        sizes = {"imdb": (133, 155), "mc": (139, 161, 183), "rt": (139, 161, 183)}
        wide = [min(sizes[k], key=lambda s: abs(s - w)) for (k, _), w in zip(items, wide)]
        gap = min(31, (W - sum(wide) - 20) / max(len(items) - 1, 1))
        x, steps = (W - sum(wide) - gap * (len(items) - 1)) / 2, []
        steps.append(f"[0]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1[b0]")
        for n, ((_, text), w) in enumerate(zip(items, wide), 1):
            shown = text.replace("%", "\\\\\\%")
            steps.append(f"[b{n-1}][{n}]overlay={x:.0f}:787,drawtext=fontfile='{FONT}':text='{shown}':fontsize={SIZE}:fontcolor=white"
                         f":x={x + 68:.0f}:y=818-14+(28-ascent)[b{n}]")
            x += w + gap
        steps.append(f"[b{len(items)}]scale=400:-2[out]")
        pills = [str(HERE / f"icons/{k}_{w}.png") for (k, _), w in zip(items, wide)]
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", "pipe:0", *sum((["-i", p] for p in pills), []),
               "-filter_complex", ";".join(steps), "-map", "[out]", "-frames:v", "1", "-q:v", "4", str(FOLDER / f"{name}.jpg")]
        r = subprocess.run(cmd, input=get(art), capture_output=True, **QUIET)
        return name, None if r.returncode == 0 else r.stderr.decode()[:200]
    except Exception as e:
        return name, f"{type(e).__name__} {e}"


def main():
    pages = {f.stem: json.loads(f.read_text("utf8"))["meta"] for f in (OUT / "meta/movie").glob("n4k-*.json") if "--" not in f.stem}
    scores = json.loads(SCORES.read_text("utf8")) if SCORES.exists() else {"rt": {}, "mc": {}}
    try:
        new = fetch_scores(sorted({v["id"] for p in pages.values() for v in p["videos"]}))
        for k in scores:
            scores[k].update(new[k])
        SCORES.write_text(json.dumps(scores, indent=0, sort_keys=True), "utf8")
    except Exception as e:
        print("kept the old scores:", type(e).__name__, file=sys.stderr)
    made = json.loads(MADE.read_text("utf8")) if MADE.exists() else {}
    FOLDER.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1:]
    jobs, marks = [], {}
    for name, p in pages.items():
        ids = [v["id"] for v in p["videos"]]
        imdb = p.get("imdbRating")
        mc, rt = (average([scores[k].get(i) for i in ids], len(ids)) for k in ("mc", "rt"))
        items = ([("imdb", f"{float(imdb):.1f}")] if imdb else []) + ([("mc", f"{mc:.0f}%")] if mc is not None else [])
        items += [("rt", f"{rt:.0f}%")] if rt is not None else []
        art = f"https://images.metahub.space/poster/medium/{ids[0]}/img"
        marks[name] = hashlib.md5(json.dumps([STYLE, art, items]).encode()).hexdigest()[:8]
        if items and (only and name in only or not only and (made.get(name) != marks[name] or not (FOLDER / f"{name}.jpg").exists())):
            jobs.append((name, art, items))
    with ThreadPoolExecutor(5) as pool:
        for name, problem in pool.map(draw, jobs):
            if problem:
                print("no poster:", name, problem, file=sys.stderr)
            else:
                made[name] = marks[name]
    if not only:
        for f in FOLDER.glob("*.jpg"):
            if f.stem not in pages:
                f.unlink()
                made.pop(f.stem, None)
    MADE.write_text(json.dumps(made, indent=0, sort_keys=True), "utf8")
    print(f"Series posters: {len(jobs)} drawn, {len(made)} of {len(pages)} in total")


if __name__ == "__main__":
    main()
