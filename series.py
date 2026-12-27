"""Find every well-known English movie series in Wikidata's open data and save them to series.json.

Runs at most once a week. If Wikidata is down, the saved list stays in use.
"""
import datetime as dt
import json
import re
import sys
import urllib.parse
import urllib.request

from build import HERE

SAVED = HERE / "series.json"
QUERY = """SELECT ?s ?sLabel ?f ?fLabel ?imdb (MIN(?d) AS ?date) ?links WHERE {
 ?s wdt:P31/wdt:P279* wd:Q24856 .
 ?f wdt:P179 ?s ; wdt:P345 ?imdb ; wikibase:sitelinks ?links ; wdt:P577 ?d ; wdt:P364 wd:Q1860 .
 FILTER(?links >= 12)
 SERVICE wikibase:label { bd:serviceParam wikibase:language "en,mul". }
} GROUP BY ?s ?sLabel ?f ?fLabel ?imdb ?links"""
# Studio lists, release phases and cartoon shorts are not a series you would sit down and watch.
NOT_A_SERIES = re.compile(r"feature film|Phase (One|Two|Three|Four|Five|Six)|Saga of|Infinity Saga|Multiverse Saga|Cinematic Universe"
                          r"|Merrie|Looney|Silly Symph|Tom and Jerry|Animation Studios|Anthology|^Q\d+$", re.I)

# Left out by name: adult films, jumbled lists, and groups that only share a director or a channel.
SKIP = {
    "Pirates", "Emmanuelle", "Batman in film", "Scooby-Doo in film", "The Mummy", "Disney Channel Original Movies", "Ealing comedies",
    "Marvel Studios Special Presentations", "Marvel Animated Features", "True-Life Adventures", "Joan Crawford Our Series Films",
    "Hanna-Barbera Superstars 10", "Cities of Love", "Love, Death and Evil trilogy", "Golden Heart trilogy", "Xavier trilogy",
}
RENAME = {
    "Spider-Man trilogy": "Spider-Man (Tobey Maguire)", "Spider-Man": "Spider-Man (Tom Holland)", "list of Barbie films": "Barbie",
    "The Amazing Spider-Man": "Spider-Man (Andrew Garfield)", "Illumination Mario films": "Super Mario Bros.", "Psycho tetralogy": "Psycho",
    "Meet the Parents trilogy": "Meet the Parents", "Goal! trilogy": "Goal!", "The Smurfs in film": "The Smurfs", "Death Trilogy": "Death trilogy",
    "Alvin and the Chipmunks in film": "Alvin and the Chipmunks", "The Angry Birds films": "Angry Birds", "Disney's Winnie-the-Pooh films": "Winnie the Pooh",
}
NOT_IN = {("The Amazing Spider-Man", "tt10872600")}  # No Way Home belongs to the Tom Holland ones


def tidy(name):
    name = re.sub(r"\s*\((film |movie )?(series|franchise|trilogy)\)|\s+(film|movie) (series|trilogy|franchise)$|\s+(series|franchise)$", "", name)
    return re.sub(r"^Eon ", "", name).strip()


def main():
    if SAVED.exists():
        age = dt.date.today() - dt.date.fromisoformat(json.loads(SAVED.read_text("utf8"))["made"])
        if age.days < 7 and "--now" not in sys.argv:
            return print("Series list is", age.days, "days old, keeping it.")
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": QUERY, "format": "json"})
    ask = urllib.request.Request(url, headers={"User-Agent": "movie-series-list/1.0 (script)", "Accept": "application/json"})
    save(json.load(urllib.request.urlopen(ask, timeout=70))["results"]["bindings"])


def save(rows):
    found = {}
    for x in rows:
        s = found.setdefault(x["s"]["value"], {"name": tidy(x["sLabel"]["value"]), "raw": x["sLabel"]["value"], "movies": {}})
        s["movies"][x["imdb"]["value"]] = (x["date"]["value"][:10], x["fLabel"]["value"], int(x["links"]["value"]))
    out = []
    for s in found.values():
        if len(s["movies"]) < 2 or len(s["movies"]) > 30 or NOT_A_SERIES.search(s["raw"]):
            continue
        if s["name"] in SKIP:
            continue
        movies = sorted(((i, m) for i, m in s["movies"].items() if (s["name"], i) not in NOT_IN), key=lambda kv: kv[1][0])
        out.append({"name": RENAME.get(s["name"], s["name"]), "fame": round(sum(m[2] for _, m in movies) / len(movies)),
                    "movies": [f"{imdb} {m[1]} {m[0][:4]}" for imdb, m in movies]})
    if len(out) < 150:
        sys.exit("Too few series found, so the saved list was left alone.")
    out.sort(key=lambda s: (-s["fame"], s["name"]))
    SAVED.write_text(json.dumps({"made": str(dt.date.today()), "series": out}, ensure_ascii=False, indent=1), "utf8")
    print("Series list:", len(out))


if __name__ == "__main__":
    main()
