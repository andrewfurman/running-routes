"""Write src/components/highlights.json for the Turkey Trot finish reels (videos and posters live in R2 at the root)."""
import json, subprocess, sys
from pathlib import Path
out_dir = Path(sys.argv[1]); dest = Path(sys.argv[2])
RUNNERS = {
    "andrew": ("Andrew", "25:50.3 · bib 379 · 248th of 1,220", "Live race clock and mile splits from Andrew's GPS watch (Strava activity 21131748636)."),
    "melissa": ("Melissa", "30:09.8 · bib 380 · 549th of 1,220", "Same course; the map and mile splits are an even-pace estimate from her official time (no GPS file)."),
}
TAKES = {"neon": "Take 1 · Neon", "inferno": "Take 2 · Inferno", "gold": "Take 3 · Gold"}
vids = []
for who, (name, result, src) in RUNNERS.items():
    for th, take in TAKES.items():
        f = out_dir / f"turkey-trot-2026-{who}-{th}.mp4"
        if not f.exists(): continue
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout)
        vids.append({"id": f.stem, "runner": name, "result": result, "take": take,
                     "title": f"{name} · Ridgefield Turkey Trot 2026 · {take}",
                     "videoUrl": f"/media/{f.name}", "posterUrl": f"/media/{f.stem}.jpg",
                     "width": 1080, "height": 1920, "durationSeconds": round(dur, 1),
                     "description": f"{src} Then the official finish-line camera, slowed down at the crossing. {round(dur)} s, 1080×1920, with sound."})
dest.write_text(json.dumps({
    "title": "Turkey Trot 2026 · finish reels",
    "subtitle": "Ridgefield Turkey Trot 5K, Thanksgiving, November 26, 2026. Three takes each for Instagram Stories or Reels. On iPhone, tap Save to Photos, then Save Video.",
    "note": "Finish footage: the race's ChronoTrack finish camera. Map: © OpenFreeMap © OpenMapTiles © OpenStreetMap contributors. Sound effects are synthesized; add music in Instagram.",
    "videos": vids}, indent=1) + "\n")
print(len(vids), "videos ->", dest)
