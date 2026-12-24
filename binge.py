"""Ready to Binge: good shows whose newest season has just finished, so there is no waiting for episodes.

Schedule data comes from TVmaze (tvmaze.com, CC BY-SA). Standard library only.
"""
import datetime as dt
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from build import CINEMETA, OUT, rating, request

TVMAZE = "https://api.tvmaze.com"
CACHE = OUT.parent / "cache-binge.json"
DAYS = 100          # how far back a season may have ended
MIN_WEIGHT = 98     # TVmaze popularity, 0 to 100
MIN_POPULARITY = 0.5  # Cinemeta's score
MIN_RATING = 7.3    # IMDb
MAX_ITEMS = 40
MIN_ITEMS = 8
KINDS = {"Scripted", "Animation"}
KIDS = {"Children"}


_turn = threading.Lock()


def tvmaze(path):
    """TVmaze allows 20 requests every 10 seconds, so requests start at least 0.55 seconds apart."""
    with _turn:
        time.sleep(0.55)
    return request(TVMAZE + path)


def suits(show):
    return show["type"] in KINDS and not KIDS & set(show["genres"]) and (show.get("weight") or 0) >= MIN_WEIGHT


def day_shows(day):
    """Ids of popular shows with an episode on one day."""
    ids = set()
    for path in (f"/schedule/web?date={day}", f"/schedule?country=US&date={day}", f"/schedule?country=GB&date={day}"):
        for ep in tvmaze(path):
            show = ep.get("show") or ep["_embedded"]["show"]
            if suits(show):
                ids.add(show["id"])
    return sorted(ids)


def finished_season(show, today):
    """Return (season number, first day, last day, episode count) if the newest season is complete."""
    if (show["_embedded"].get("nextepisode") or {}).get("airdate"):
        return None
    aired = [e for e in show["_embedded"]["episodes"] if e.get("airdate") and e.get("type") == "regular"]
    if not aired:
        return None
    number = max(e["season"] for e in aired)
    eps = [e for e in aired if e["season"] == number]
    last = max(e["airdate"] for e in eps)
    info = next((s for s in show["_embedded"]["seasons"] if s["number"] == number), {})
    if last > today or len(eps) < 3 or len(eps) < (info.get("episodeOrder") or 0):
        return None
    return number, min(e["airdate"] for e in eps), last, len(eps)


def main():
    today = dt.date.today()
    cutoff = (today - dt.timedelta(days=DAYS)).isoformat()
    cache = json.loads(CACHE.read_text("utf8")) if CACHE.exists() else {"days": {}}
    if cache.get("built") == today.isoformat() and (OUT / "catalog/series/binge.json").exists() and "--force" not in sys.argv:
        print("Binge: already built today")
        return
    days = cache["days"]
    # The last few days can still change, so those are read again.
    wanted = [(today - dt.timedelta(days=back)).isoformat() for back in range(DAYS, -1, -1)]
    wanted = [d for n, d in enumerate(reversed(wanted)) if d not in days or n < 3]
    with ThreadPoolExecutor(4) as pool:
        days.update(zip(wanted, pool.map(day_shows, wanted)))
    cache["days"] = {d: v for d, v in days.items() if d >= cutoff}
    ids = sorted({i for v in cache["days"].values() for i in v})

    def load(i):
        return tvmaze(f"/shows/{i}?embed[]=seasons&embed[]=episodes&embed[]=nextepisode")

    print(f"Binge: checking {len(ids)} shows", flush=True)
    items = []
    with ThreadPoolExecutor(4) as pool:
        for show in pool.map(load, ids):
            imdb = (show.get("externals") or {}).get("imdb")
            done = finished_season(show, today.isoformat())
            if suits(show) and imdb and done and done[2] >= cutoff:
                items.append((show, imdb, done))

    def look(item):
        try:
            return item, request(f"{CINEMETA}/meta/series/{item[1]}.json").get("meta") or {}
        except Exception as e:
            print("skipped", item[0]["name"], type(e).__name__, file=sys.stderr)
            return item, {}

    with ThreadPoolExecutor(4) as pool:
        full = [(i, m) for i, m in pool.map(look, items) if m.get("poster")]
    def liked(show, m):
        if (m.get("popularity") or 0) < MIN_POPULARITY:
            return False
        if not rating(m):  # brand new shows have no rating yet, so only the biggest get in
            return show["weight"] == 100
        return rating(m) >= (MIN_RATING if show["language"] == "English" else 8)

    def score(item):
        (_, _, (_, _, last, _)), m = item
        age = (today - dt.date.fromisoformat(last)).days
        return (m.get("popularity") or 0) * (1 - age / (DAYS * 1.6))  # newer endings first

    good = sorted(((i, m) for i, m in full if liked(i[0], m)), key=score, reverse=True)
    good = good[:MAX_ITEMS]
    print(f"Binge: {len(items)} finished, {len(good)} made the row")
    if len(good) < MIN_ITEMS:
        sys.exit("Too few finished shows found, so the published list was left alone.")

    metas = []
    for (show, imdb, (number, first, last, count)), m in good:
        when = dt.date.fromisoformat(last)
        whole = "Limited series" if show["status"] == "Ended" and number == 1 else f"Season {number}"
        text = f"{whole} is complete · {count} episodes · finished {when:%b} {when.day}"
        keep = ("name", "poster", "background", "logo", "releaseInfo", "runtime", "imdbRating", "genres")
        metas.append({"id": imdb, "type": "series", "posterShape": "poster", **{k: m[k] for k in keep if m.get(k)},
                      "description": text + ".\n" + (m.get("description") or "")})
        print(last, imdb, m["name"], m.get("imdbRating"), show["weight"], "|", text)
    (OUT / "catalog/series").mkdir(parents=True, exist_ok=True)
    (OUT / "catalog/series/binge.json").write_text(json.dumps({"metas": metas}, ensure_ascii=False, indent=1), "utf8")
    cache["built"] = today.isoformat()
    CACHE.write_text(json.dumps(cache, separators=(",", ":")), "utf8")


if __name__ == "__main__":
    main()
