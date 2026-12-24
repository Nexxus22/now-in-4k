"""Builds the "Now in 4K" Stremio row: popular new movies that have a real 4K release.

Only titles, dates and formats are read from the release index. No download
links are stored or published. Standard library only.
"""
import datetime as dt
import json
import pathlib
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).parent
OUT = HERE / "docs"
CACHE = HERE / "cache.json"

INDEX = "https://api.knaben.org/v1"
CINEMETA = "https://v3-cinemeta.strem.io"
DAYS = 75              # how long a movie stays in the row
MIN_POPULARITY = 0.8   # Cinemeta's score; hides movies nobody has heard of
MAX_ITEMS = 40
MIN_ITEMS = 5          # fewer than this means a source broke, so keep the old list

GOOD_GROUPS = {
    "flux", "byndr", "chortle", "framestor", "cinephiles", "playweb", "playbd", "bitor", "ntb", "kitsune",
    "hallowed", "cupcakes", "supply", "12gaugeshotgun", "xebec", "poke", "hone", "dreamhd", "immortal", "w4nk3r",
    "triton", "sic", "epsilon", "cakes", "successfulcrab", "nosivid", "accomplishedyak", "tepes", "smurf",
}
# Camera copies, cinema copies, upscales and bundles never count.
BAD = re.compile(
    r"\b(cam|hdcam|camrip|ts|hdts|telesync|telecine|tc|hdtc|scr|screener|dcp|upscaled?|ai[ .-]?enhanced|collection|"
    r"trilogy|duology|saga|pack|sample|trailer|s\d\d(e\d\d)?|season|fanedit)\b", re.I)
# Smaller copies made from the real 4K version. One proves little, but it backs up another release.
COPY = re.compile(
    r"\b(webrip|brrip|bdrip|dvdrip|av1|yts|yify|rarbg|cyber|nahom|mircrew|4klight|hdlight|mini|tigole|qxr|"
    r"psa|kontrast|neonoir|csp)\b", re.I)
SOURCE = re.compile(r"\b(web[ .-]?dl|webrip|brrip|bdrip|web|blu-?ray|remux|uhd)\b", re.I)
DISC = re.compile(r"\b(blu-?ray|remux|uhd)\b", re.I)
YEAR = re.compile(r"[ (\[]((?:19|20)\d\d)(?=[ )\]]|$)")


def request(url, body=None, tries=3):
    headers = {"User-Agent": "Mozilla/5.0 (now-in-4k)", "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=25) as r:
                return json.load(r)
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(2 * (attempt + 1))


def norm(title):
    t = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    t = re.sub(r"['`]", "", t)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def parse(hit):
    """Return (title, year, group, is_disc, tags, is_copy) for a real 4K movie release, else None."""
    raw = re.sub(r"\.(mkv|mp4|m2ts|iso)$", "", hit["title"].strip(), flags=re.I)
    text = re.sub(r"[._]+", " ", raw)
    if not re.search(r"\b2160p\b", text, re.I) or BAD.search(text) or not SOURCE.search(text):
        return None
    size = hit.get("bytes") or 0
    if not 2e9 <= size <= 130e9:
        return None
    copy = bool(COPY.search(text)) or size < 7e9
    years = [m for m in YEAR.finditer(text) if m.start() > 0]
    if not years:
        return None
    y = years[0] if len(years) == 1 else [m for m in years if m.start() < text.lower().find("2160p")][-1:] or years[:1]
    y = y[0] if isinstance(y, list) else y
    title = text[:y.start()].strip(" ([-")
    g = re.search(r"-\s?([A-Za-z0-9]{2,20})\]?\s*$", raw)
    tags = []
    if re.search(r"\b(dv|dovi|dolby ?vision)\b", text, re.I):
        tags.append("Dolby Vision")
    elif re.search(r"\bhdr", text, re.I):
        tags.append("HDR")
    if re.search(r"\batmos\b", text, re.I):
        tags.append("Atmos")
    return title, int(y.group(1)), (g.group(1).lower() if g else ""), bool(DISC.search(text)), tags, copy


def search_index(query, size=300, start=0):
    return request(INDEX, {
        "search_type": "100%", "search_field": "title", "query": query, "order_by": "date",
        "order_direction": "desc", "categories": [3000000], "size": size, "from": start,
        "hide_unsafe": True, "hide_xxx": True})["hits"]


def is_real(rel):
    """Decide whether the releases of one movie add up to a real 4K version."""
    real = [(h, p) for h, p in rel if not p[5]]
    if any(p[2] in GOOD_GROUPS for _, p in real):
        return True
    if len({(p[2], round(h["bytes"] / 1e9)) for h, p in real}) >= 2:
        return True
    # Copies alone are not proof: some are upscaled from 1080p and still say 2160p.
    return any(h["bytes"] >= 10e9 for h, _ in real) and len(rel) >= 2


def day(hit):
    return hit["date"][:10]


def find_movie(title, year):
    """Match a release name to one IMDb movie, taking the best known one when names clash."""
    q = urllib.parse.quote(title)
    metas = request(f"{CINEMETA}/catalog/movie/top/search={q}.json").get("metas", [])
    want = norm(title)
    names = {}
    for m in metas:
        found = re.match(r"\d{4}", str(m.get("releaseInfo") or ""))
        if norm(m["name"]) == want and found and abs(int(found.group()) - year) <= 1:
            names[m["id"]] = m["name"]
    full = [request(f"{CINEMETA}/meta/movie/{i}.json").get("meta") or {} for i in list(names)[:4]]
    # Keep the name the releases use: a renamed movie can still have its old name in the details.
    full = [{**m, "name": names[m["id"]]} for m in full if m.get("id") in names]
    return max(full, key=lambda m: m.get("popularity") or 0, default=None)


def history(title, year):
    """All proper 4K releases of one movie: first day out, first disc day, formats, group count."""
    rel = []
    for h in search_index(f"{norm(title)} {year} 2160p"):
        p = parse(h)
        if p and norm(p[0]) == norm(title) and p[1] == year:
            rel.append((h, p))
    return rel


def describe(item, meta):
    when = dt.date.fromisoformat(item["first"])
    bits = [f"In 4K since {when:%b} {when.day}"] + item["tags"]
    if item["disc"]:
        bits.append("4K Blu-ray out")
    return " · ".join(bits) + "\n" + (meta.get("description") or "")


def main():
    today = dt.date.today()
    cutoff = (today - dt.timedelta(days=DAYS)).isoformat()
    cache = json.loads(CACHE.read_text("utf8")) if CACHE.exists() else {}

    pages = [(f"{y} 2160p", s) for y in (today.year, today.year - 1) for s in range(0, 1500, 300)]
    with ThreadPoolExecutor(3) as pool:
        feeds = list(pool.map(lambda a: search_index(a[0], 300, a[1]), pages))
    found = {}
    for hit in (h for f in feeds for h in f):
        p = parse(hit)
        if p and day(hit) >= cutoff and p[1] >= today.year - 1:
            found.setdefault((norm(p[0]), p[1]), p[0])

    def check(entry):
        (key, year), title = entry
        old = cache.get(f"{key}|{year}")
        try:
            rel = history(title, year)
            if not is_real(rel):
                return None
            first = min(day(h) for h, _ in rel)
            if old:
                first = min(first, old["first"])
            if first < cutoff:
                return None
            meta = find_movie(title, year)
            if not meta or (meta.get("popularity") or 0) < MIN_POPULARITY:
                return None
            tags = [t for t in ("Dolby Vision", "HDR", "Atmos") if any(t in p[4] for _, p in rel)]
            if "Dolby Vision" in tags and "HDR" in tags:
                tags.remove("HDR")
            return {"key": f"{key}|{year}", "first": first, "disc": any(p[3] for _, p in rel), "tags": tags, "meta": meta}
        except Exception as e:
            print("skipped", title, type(e).__name__, file=sys.stderr)
            return None

    with ThreadPoolExecutor(4) as pool:
        items = [i for i in pool.map(check, found.items()) if i]
    unique = {}
    for i in items:
        old = unique.get(i["meta"]["id"])
        if not old or i["first"] < old["first"]:
            unique[i["meta"]["id"]] = i
    items = sorted(unique.values(), key=lambda i: (i["first"], i["meta"].get("popularity") or 0), reverse=True)[:MAX_ITEMS]
    print(f"{len(found)} new 4K titles checked, {len(items)} made the row")
    if len(items) < MIN_ITEMS:
        sys.exit("Too few movies found, so the published list was left alone.")

    metas = []
    for i in items:
        m = i["meta"]
        row = {k: m[k] for k in ("id", "name", "poster", "background", "logo", "releaseInfo", "runtime", "imdbRating", "genres") if m.get(k)}
        metas.append({**row, "type": "movie", "posterShape": "poster", "description": describe(i, m)})
        print(i["first"], m["id"], m["name"], round(m.get("popularity") or 0, 2), ", ".join(i["tags"]), "| disc" if i["disc"] else "")
    (OUT / "catalog/movie").mkdir(parents=True, exist_ok=True)
    (OUT / "catalog/movie/now-in-4k.json").write_text(json.dumps({"metas": metas}, ensure_ascii=False, indent=1), "utf8")
    CACHE.write_text(json.dumps({i["key"]: {"first": i["first"]} for i in items}, indent=1), "utf8")


if __name__ == "__main__":
    main()
