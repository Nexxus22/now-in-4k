"""Channels: press play and random episodes keep coming, like TV used to be.

A page lists shuffled episodes as if they were one season, so Stremio plays the next one by itself. New shuffle every day.
"""
import datetime as dt
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor

from build import CINEMETA, HERE, OUT, list_day, request
from posters import URL

LINEUP = HERE / "channels.json"
LENGTH = 60  # episodes on a channel each day


def show(imdb):
    m = request(f"{CINEMETA}/meta/series/{imdb}.json").get("meta") or {}
    today = str(dt.date.today())
    eps = [v for v in m.get("videos") or [] if v.get("season") and v.get("episode") and "1900" < str(v.get("released") or "")[:10] <= today]
    return imdb, {"name": m.get("name"), "background": m.get("background"), "logo": m.get("logo"), "genres": m.get("genres"), "runtime": m.get("runtime"), "eps": eps}


def shuffled(shows, rnd):
    """Take turns between the shows, so a long one does not fill the channel. No episode comes twice."""
    decks = [rnd.sample(s["eps"], len(s["eps"])) for s in shows]
    out, last = [], None
    while any(decks) and len(out) < LENGTH:
        ready = [n for n, d in enumerate(decks) if d and (n != last or sum(map(bool, decks)) == 1)]
        last = rnd.choice(ready)
        out.append((shows[last], decks[last].pop()))
    return out


def main():
    lineup = json.loads(LINEUP.read_text("utf8"))
    ids = {i for c in lineup for i in c["shows"]}
    with ThreadPoolExecutor(5) as pool:
        shows = dict(pool.map(show, ids))
    tiles, folder = [], OUT / "meta/series"
    folder.mkdir(parents=True, exist_ok=True)
    for c in lineup:
        on = [shows[i] for i in c["shows"] if shows[i]["eps"]]
        if not on:
            print("nothing on:", c["name"], file=sys.stderr)
            continue
        rnd = random.Random(f"{list_day()} {c['id']}")
        order = shuffled(on, rnd)
        first = on[0]
        what = f"Random episodes of {first['name']}" if len(on) == 1 else "Random episodes of " + ", ".join(s["name"] for s in on)
        tile = {"id": f"n4k-tv-{c['id']}", "type": "series", "name": c["name"], "posterShape": "poster",
                "poster": f"https://images.metahub.space/poster/medium/{c['shows'][0]}/img", "background": first["background"],
                "genres": first["genres"], "description": f"{what}. Press play on the first one and the rest follow. New order every day."}
        if len(on) == 1:
            tile["logo"] = first["logo"]
            tile["poster"] = URL.format(c["shows"][0])  # one show, so its ratings fit
        videos = [{"id": v["id"], "title": (f"{s['name']} · " if len(on) > 1 else "") + f"S{v['season']}E{v['episode']} · {v.get('name') or v.get('title') or ''}".rstrip(" ·"),
                   "season": 1, "episode": n, "released": v.get("released"), "thumbnail": v.get("thumbnail"), "overview": v.get("overview") or v.get("description") or ""}
                  for n, (s, v) in enumerate(order, 1)]
        tiles.append({k: v for k, v in tile.items() if v})
        (folder / f"{tile['id']}.json").write_text(json.dumps({"meta": {**tiles[-1], "videos": videos}}, ensure_ascii=False), "utf8")
    if len(tiles) < len(lineup) / 2:
        sys.exit("Too few channels, so the published row was left alone.")
    (OUT / "catalog/series").mkdir(parents=True, exist_ok=True)
    (OUT / "catalog/series/channels.json").write_text(json.dumps({"metas": tiles}, ensure_ascii=False, indent=1), "utf8")
    print("Channels:", [(t["name"]) for t in tiles])


if __name__ == "__main__":
    main()
