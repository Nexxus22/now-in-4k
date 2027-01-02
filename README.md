# Now in 4K

Twelve Stremio rows that keep themselves fresh:

- **Now in 4K:** popular new movies that just got a real 4K version, newest first.
- **Tonight's Picks:** ten well-liked movies, one per mood, swapped every morning. Movies with a real 4K version go first.
- **Ready to Binge:** good shows whose newest season just finished, so there is no waiting for episodes.
- **Shows Off Your TV:** the movies named most often on "best looking 4K disc" lists.
- **Crime & Thrillers:** well rated crime shows and movies taking turns, in a new order every day.
- **Popular on Streaming:** the daily US Top 10 of eight streaming services, mixed into one row.
- **Popular Movies in America** and **Popular Shows in America:** the Top 10 of all eight services added up, biggest first. Bigger services count more (rough estimates), and so do titles people look up a lot.
- **Now in Theaters:** movies playing in US cinemas that are not out at home yet, biggest first.
- **Under 100 Minutes:** good movies that fit a short evening, with the length on each one.
- **IMAX:** movies whose IMAX version, with the taller picture, is out.
- **Movie Series:** whole movie series on one page. When one movie ends, Stremio starts the next one.

**[Movie night](https://nexxus22.github.io/now-in-4k/)** shows the same rows as a web page for your phone or tablet. Pick something, or let it surprise you, and open it in Stremio.

How it works:

- It updates by itself every 6 hours. No server, keys or accounts are used.
- It only publishes names, posters, dates and short notes. It has no streams and no download links.
- A movie leaves Now in 4K 75 days after its 4K version came out.
- A brand-new sequel joins its marathon 100 days after release, or once it has a real 4K version.
- A show leaves Ready to Binge 100 days after its season ended.

| File | Makes |
|---|---|
| `build.py` | Now in 4K and IMAX |
| `tonight.py` | Tonight's Picks |
| `binge.py` | Ready to Binge |
| `crime.py` | Crime & Thrillers |
| `showcase.py` | Shows Off Your TV, from the counts in `showcase.json` |
| `foryou.py` | A fresh daily pick from the ranked lists in `foryou.json`, made with [EASE](https://arxiv.org/abs/1905.03375) and the [MovieLens 32M](https://grouplens.org/datasets/movielens/32m/) ratings (Harper and Konstan, 2015, https://doi.org/10.1145/2827872). Lists are for non-commercial use, under the MovieLens terms |
| `posters.py` | Posters with ratings on them, from the free tier of [RatingPosterDB](https://ratingposterdb.com/) |
| `everything.py` | One big list for Discover, with movies and shows from every service |
| `series_posters.py` | Series posters with average scores. IMDb from Cinemeta, the rest from Wikidata |
| `streaming.py` | Popular on Streaming, Popular Movies and Popular Shows, from the Top 10 lists in the public [TOP X](https://topx.stremio-italia.eu) addon |
| `theaters.py` | Now in Theaters, from Wikipedia's [lists of American films](https://en.wikipedia.org/wiki/List_of_American_films_of_2026) (CC BY-SA) |
| `season.py` | In Season: one row that changes with the calendar, from `seasons.json` |
| `mirrors.py` | Marvel rows from other public addons, so they can have rating posters |
| `marathon.py` | Movie Series, from the series in `marathons.json` |

The settings are at the top of each file.

Add new rows at the end of `docs/manifest.json`. Stremio numbers rows by their place, so a new row in the middle scrambles the order people have set.

TV schedules come from [TVmaze](https://www.tvmaze.com) (CC BY-SA). Movie and show details come from Stremio's Cinemeta.
