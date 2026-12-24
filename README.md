# Now in 4K

Five Stremio rows that keep themselves fresh:

- **Now in 4K:** popular new movies that just got a real 4K version, newest first.
- **Tonight's Picks:** ten well-liked movies, one per mood, swapped every morning.
- **Ready to Binge:** good shows whose newest season just finished, so there is no waiting for episodes.
- **Shows Off Your TV:** the movies named most often on "best looking 4K disc" lists.
- **IMAX:** movies whose IMAX version, with the taller picture, is out.

How it works:

- It updates by itself every 6 hours. No server, keys or accounts are used.
- It only publishes names, posters, dates and short notes. It has no streams and no download links.
- A movie leaves Now in 4K 75 days after its 4K version came out.
- A show leaves Ready to Binge 100 days after its season ended.

| File | Makes |
|---|---|
| `build.py` | Now in 4K and IMAX |
| `tonight.py` | Tonight's Picks |
| `binge.py` | Ready to Binge |
| `showcase.py` | Shows Off Your TV, from the counts in `showcase.json` |

The settings are at the top of each file.

TV schedules come from [TVmaze](https://www.tvmaze.com) (CC BY-SA). Movie and show details come from Stremio's Cinemeta.
