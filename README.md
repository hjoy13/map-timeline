# Map Timeline

Turn your Google Maps Timeline into a vertical travel video. Your trips are drawn day by day on a dark satellite map, with a kilometre counter, dates and place names.

![Four moments from a video of made-up trips around Iceland: a coast road below a glacier, winding fjord roads, a flight, and the closing map with all trips](docs/example.webp)

*The trips in this picture are made up.*

- 1080 x 1920, the format of Reels, Shorts and TikTok
- Silent, with built-in music, or with your own song
- Trips follow real roads, rails and streets, and flights are drawn as arcs
- Works in any country: the right map is found from your trips
- Runs on your own computer, and your Timeline file is never uploaded
- Trails near the places where you sleep are moved, so the video does not show your door

## What you need

- [Docker](https://docs.docker.com/get-docker/) with Docker Compose
- About 3 GB of free disk space
- About 5 GB of free memory for full speed (with less, it draws more slowly)
- Your Timeline file, [exported from your phone](#get-your-timeline-file)

## Quick start

### 1. Get the program

You do this only once. It takes a few minutes.

```
mkdir my-timeline
cd my-timeline
git clone https://github.com/hjoy13/map-timeline.git
cd map-timeline
docker compose build
```

### 2. Add your Timeline file

Put it next to the `map-timeline` folder, not inside it. This way it cannot end up on GitHub by accident.

```
my-timeline/
├── Timeline.json      your file (any name is fine)
└── map-timeline/      this project
```

### 3. Make the video

Run one of these inside the `map-timeline` folder.

Without music:

```
docker compose run --rm video-gpu "Timeline.json"
```

With music:

```
docker compose run --rm video-gpu "Timeline.json" --music
```

The video is saved next to your Timeline file, as `Timeline.mp4` or `Timeline with music.mp4`.

> **Windows, Mac, or no Intel or AMD graphics card?** Write `video` instead of `video-gpu`. The video is the same, but it takes two to three times as long.

On the test computer, a full year took about 3 minutes with the graphics card. The first video of a country takes longer, because its map is downloaded once.

## Music

Use your own song. Put it next to your Timeline file:

```
docker compose run --rm video-gpu "Timeline.json" --song "my song.mp3"
```

Add music to a finished video. The picture stays the same, and the silent video is kept:

```
docker compose run --rm video add-music "Timeline.mp4"
docker compose run --rm video add-music "Timeline.mp4" --song "my song.mp3"
```

The built-in music is made by [music.py](music.py) without samples, and it fits the length of the video. If you use your own song, check that you are allowed to post it.

## Dates and other options

Without dates, the whole file is used. Options go at the end of the command:

```
docker compose run --rm video-gpu "Timeline.json" --year 2025 --music
docker compose run --rm video-gpu "Timeline.json" --from 2025-06-01 --to 2025-06-14
```

| Option | What it does |
|---|---|
| `--year 2025` | Uses only this year. |
| `--from 2025-06-01` `--to 2025-06-14` | Uses only these days. Either one also works alone. |
| `--music` | Adds the built-in music. |
| `--song "my song.mp3"` | Adds your own song. |
| `--title "MY TRIPS"` | Changes the heading. Normally it is the country, such as ICELAND TIMELINE. |
| `--seconds 60` | Sets the length, from 17 to 600 seconds. Normally it is as long as the trips need, but never over 90 seconds. |
| `--privacy 400` | Moves trails near the places where you sleep by at least this many metres. Normally 250. Use 0 to turn it off. |
| `--out "my video"` | Sets the name of the video. |

A finished video is never overwritten. If the name is taken, the new one gets a number, such as `Timeline (2).mp4`.

If your files are in another folder, name it first (Linux and Mac):

```
DATA=/path/to/folder docker compose run --rm video-gpu "Timeline.json"
```

## Get your Timeline file

Menu names can differ a little between phones. Google explains it for [Android](https://support.google.com/maps/answer/14169818) and [iPhone](https://support.google.com/accounts/answer/4388034).

- **Android:** Settings > Location > Location services > Timeline > Export Timeline data
- **iPhone:** Google Maps > your picture > Settings > Personal content > Export Timeline data. The file is called `location-history.json`.

Older Timeline files from Google Takeout do not work.

## Your own places and boat routes

This is optional. Put a text file called `my-settings.txt` next to your Timeline file:

```
# extra names on the map: name, latitude, longitude, side of the label
# ("always" keeps the label visible)
place: Blue Lagoon, 63.8804, -22.4495
place: Landmannalaugar, 63.9907, -19.0606, left, always

# phones record very little at sea: points of a boat route, harbour to harbour
boat route: 63.530 -20.120, 63.500 -20.165, 63.465 -20.225, 63.446 -20.268

# fastest real travel on the ground in a country, in km/h (normally 160)
# (faster GPS jumps count as errors)
top speed: IS 110
```

## Privacy

- **Your Timeline file stays on your computer.** Only maps are downloaded. The map servers can see which areas were asked for, but not your trips.
- **Home:** the program finds the places where you sleep, and moves the trails near them by 250 to 400 metres. This hides your door, but people can still recognise the neighbourhood.
- **Other places are not hidden**, such as work, school or the homes of friends. Watch the video before you post it.
- **Git:** the [.gitignore](.gitignore) keeps JSON files, videos, songs and `my-settings.txt` out of this repository.

## If something goes wrong

| Problem | What to do |
|---|---|
| An error about `/dev/dri` | Write `video` instead of `video-gpu`. |
| `Cannot find "Timeline.json"` | Put the file in the folder above `map-timeline`, and check the name. |
| A download stops | Run the same command again. It continues where it stopped. |
| Memory ran out | Close other programs. In Docker Desktop, give Docker more memory. |

It has been tested on Linux, but not yet on Windows or Mac. The iPhone format has only been tested with a converted Android file.

To remove the program and the downloaded maps from Docker (your videos stay):

```
docker compose down -v --rmi all
```

## How it works

[make.py](make.py) runs all steps in this order:

| Step | File |
|---|---|
| Read the Timeline file from Android or iPhone | [timeline.py](timeline.py) |
| Drop GPS jumps that nobody could have travelled, build the trips, and move the trails near home | [clean.py](clean.py) |
| Find the country and download its OpenStreetMap data | [regions.py](regions.py) |
| Pick the roads, rails, streets and place names near the trips | [extract_osm.py](extract_osm.py) |
| Match every trip to the most likely route | [match.py](match.py) |
| Prepare the trips and labels for drawing | [build.py](build.py) |
| Plan the video and download the map pictures | [web/plan.mjs](web/plan.mjs), [fetch_tiles.py](fetch_tiles.py) |
| Set the timing, camera and labels | [web/story.js](web/story.js) |
| Draw every frame in a hidden browser and send it to ffmpeg | [web/app.js](web/app.js), [web/render.mjs](web/render.mjs) |
| Make the music | [music.py](music.py) |

After you change the code, run `docker compose build` again.

## Maps, fonts and licences

The code is under the [MIT licence](LICENSE), so anyone may use, change and share it. The maps and fonts keep their own licences:

- Roads, rails and place names: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors (ODbL), downloaded from [Geofabrik](https://download.geofabrik.de/)
- Base map: [OpenFreeMap](https://openfreemap.org/) and [OpenMapTiles](https://openmaptiles.org/), drawn with [MapLibre GL JS](https://maplibre.org/)
- Satellite pictures: [EOxCloudless](https://cloudless.eox.at/) by EOX (contains modified Copernicus Sentinel data 2016), CC BY 4.0
- Fonts: Inter and DejaVu Sans Mono, with their licences in [web/fonts](web/fonts)

The small credit text at the bottom of the video must stay, because the map licences ask for it.
