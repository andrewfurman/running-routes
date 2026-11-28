# Turkey Trot finish reels

Vertical (1080×1920, 30 fps, H.264 + AAC) Instagram Story / Reel edits for the Ridgefield Turkey Trot 5K, Nov 26, 2026: an animated route map with a live race clock and mile-split call-outs, then the race's own finish-line footage with a speed ramp, slow motion, a white flash, particle explosion, shockwave, camera shake and RGB split at the crossing, and an end card. Three looks (`neon`, `inferno`, `gold`) per runner.

- `basemap.py` renders one large OpenFreeMap basemap (MapLibre in headless Chromium, no API key) around the GPS track and records the track's pixel coordinates. CARTO raster tiles now need an API key (unkeyed tiles are watermarked), so they are not used.
- `reel.py` draws every frame with numpy + PIL (no GPU) and pipes them to ffmpeg; sound effects (heartbeat, whooshes, riser, boom) are synthesized in numpy. No music is included; add it in Instagram.
- `andrew.json` / `melissa.json` hold the timing: official time, watch offset (Andrew's watch started 45 s after the gun), the track index at the finish, and the crossing time and focus point in each 20-second ChronoTrack clip (found frame by frame from the bib). Melissa has no GPS file, so her map and splits are an even-pace estimate over the same course and are labeled as such.
- `build_highlights.py` writes `src/components/highlights.json` for the Videos tab.

```sh
python basemap.py track.geojson 1505 dark /tmp/cs/reel-cache/base-dark.png
python reel.py andrew.json neon turkey-trot-2026-andrew-neon.mp4
python build_highlights.py <dir with the mp4s> ../../src/components/highlights.json
```

Paths in the JSON files point at a scratch folder (`/tmp/cs`): the Strava track (`strava/tracks/21131748636.geojson` in R2) and the two finish clips (`races/` in R2). Fonts: Anton and Inter (SIL OFL), set with `FONTS`. Rendered MP4s and JPEG posters live in the R2 bucket `running-routes-media` at the root (served by `/media/`), not in Git.
