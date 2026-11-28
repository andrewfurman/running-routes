"""Turkey Trot finish Reel: animated route map with a live race clock and mile splits, then the real finish-line
footage with a speed ramp, slow motion and a procedural explosion at the crossing. 1080x1920, 30 fps, H.264 + AAC.

    python reel.py <runner.json> <theme> <out.mp4>

Everything is drawn here with numpy + PIL (no GPU needed) and piped to ffmpeg. Basemap: CARTO tiles
OpenFreeMap (© OpenMapTiles © OpenStreetMap contributors), attribution printed on the map."""
import json, math, subprocess, sys, wave, io, os, urllib.request
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops, ImageEnhance

W, H, FPS = 1080, 1920, 30
FONTS = Path(os.environ.get("FONTS", "/home/exedev/repos/personal/family-newspaper/tools/fonts"))
CACHE = Path("/tmp/cs/reel-cache"); CACHE.mkdir(parents=True, exist_ok=True)


def font(name, size, weight=None):
    f = ImageFont.truetype(str(FONTS / name), size)
    if weight:
        try: f.set_variation_by_axes([weight])
        except Exception: pass
    return f


ANTON = lambda s: font("Anton-Regular.ttf", s)
INTER = lambda s, w=800: font("Inter-VF.ttf", s, w)

THEMES = {
    "neon": dict(tiles="dark", route=(0, 229, 255), glow=(255, 0, 200), accent=(0, 229, 255), text=(255, 255, 255),
                 boom=[(255, 255, 255), (180, 250, 255), (0, 229, 255), (255, 0, 200), (90, 0, 160)], tint=None, bars=False),
    "inferno": dict(tiles="dark", route=(255, 170, 0), glow=(255, 40, 0), accent=(255, 90, 0), text=(255, 240, 220),
                    boom=[(255, 255, 240), (255, 230, 120), (255, 150, 0), (255, 60, 0), (120, 20, 10)], tint=(70, 10, 0), bars=False),
    "gold": dict(tiles="dark", route=(255, 205, 80), glow=(255, 140, 0), accent=(255, 205, 80), text=(255, 250, 235),
                 boom=[(255, 255, 255), (255, 240, 190), (255, 205, 80), (230, 120, 20), (60, 40, 20)], tint=(20, 14, 0), bars=True),
}


def mmss(t, tenths=False):
    t = max(0.0, t)
    m, s = int(t // 60), t - 60 * int(t // 60)
    return f"{m}:{s:04.1f}" if tenths else f"{m}:{int(s):02d}"


# ---------- map ----------
Z, TILE = 16, 512


def merc(lon, lat):
    n = TILE * 2 ** Z
    x = (lon + 180) / 360 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def basemap(coords, style):
    """Prerendered OpenFreeMap image (basemap.py) and the track's pixel coordinates on it."""
    png = CACHE / f"base-{style}.png"
    meta = json.load(open(str(png).replace(".png", ".json")))
    return Image.open(png).convert("RGB"), [tuple(p) for p in meta["points"]]


def carto_basemap(coords, style):  # unused: CARTO now requires an API key (watermarked tiles)
    pts = [merc(*c) for c in coords]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    pad = 1400
    x0, x1, y0, y1 = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad
    tx0, tx1, ty0, ty1 = int(x0 // TILE), int(x1 // TILE), int(y0 // TILE), int(y1 // TILE)
    img = Image.new("RGB", ((tx1 - tx0 + 1) * TILE, (ty1 - ty0 + 1) * TILE))
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            f = CACHE / f"{style}-{Z}-{tx}-{ty}.png"
            if not f.exists():
                req = urllib.request.Request(f"https://basemaps.cartocdn.com/{style}/{Z}/{tx}/{ty}@2x.png",
                                             headers={"User-Agent": "running-routes-reel/1.0 (personal video)"})
                f.write_bytes(urllib.request.urlopen(req, timeout=30).read())
            img.paste(Image.open(f).convert("RGB"), ((tx - tx0) * TILE, (ty - ty0) * TILE))
    ox, oy = tx0 * TILE, ty0 * TILE
    return img, [(x - ox, y - oy) for x, y in pts]


def ease(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def glow_layer(size, draw_fn, blur):
    lay = Image.new("RGBA", size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(lay))
    return lay.filter(ImageFilter.GaussianBlur(blur)), lay


def text_center(d, xy, s, f, fill, stroke=0, sfill=(0, 0, 0)):
    b = d.textbbox((0, 0), s, font=f, stroke_width=stroke)
    d.text((xy[0] - (b[2] - b[0]) / 2 - b[0], xy[1] - b[1]), s, font=f, fill=fill, stroke_width=stroke, stroke_fill=sfill)


def hud_glow(img, draw_fn, color, blur=14):
    g, l = glow_layer(img.size, draw_fn, blur)
    img.alpha_composite(g); img.alpha_composite(g); img.alpha_composite(l)


def map_frames(R, T, bm, pts):
    """Route scene: progress from race clock 0 to the footage hand-off. Yields RGB frames."""
    n = int(R["map_seconds"] * FPS)
    t_end = R["finish_s"] - R["footage_lead"]
    cum = [0.0]
    for i in range(len(pts) - 1):
        cum.append(cum[-1] + math.dist(pts[i], pts[i + 1]))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    cx_all, cy_all = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    fit = min(W * 0.78 / (max(xs) - min(xs)), H * 0.5 / (max(ys) - min(ys)))
    splits = R["splits"]
    big = ANTON(210); lab = INTER(34, 700); small = INTER(30, 600); tiny = INTER(22, 500)
    cam = None
    shown = {}
    for f in range(n):
        v = f / (n - 1)
        # race clock: quick ease-in for the first 0.6 s, then near-linear
        # race clock: fast until 12 s before the last mile marker, then slower so the last call-out gets its moment
        t_slow = max(0.0, (splits[-1][0] if splits else t_end) - 12)
        vb = 0.72
        t = t_slow * v / vb if v < vb else t_slow + (t_end - t_slow) * (v - vb) / (1 - vb)
        idx = R["index_at"](t)
        i0 = int(min(max(idx, 0), len(pts) - 1)); fr = idx - i0
        p = pts[i0] if i0 + 1 >= len(pts) else (pts[i0][0] + (pts[i0 + 1][0] - pts[i0][0]) * fr, pts[i0][1] + (pts[i0 + 1][1] - pts[i0][1]) * fr)
        # camera: wide overview, then follow the dot zoomed in
        zv = ease((v - 0.05) / 0.25)
        scale = fit + (1.15 - fit) * zv
        tx = cx_all + (p[0] - cx_all) * zv; ty = cy_all + (p[1] - cy_all) * zv + 120 * zv
        cam = (tx, ty) if cam is None else (cam[0] * 0.82 + tx * 0.18, cam[1] * 0.82 + ty * 0.18)
        sw, sh = W / scale, H / scale
        box = (cam[0] - sw / 2, cam[1] - sh / 2, cam[0] + sw / 2, cam[1] + sh / 2)
        frame = bm.crop(tuple(int(b) for b in box)).resize((W, H), Image.BILINEAR)
        if T["tint"]:
            frame = Image.blend(frame, Image.new("RGB", (W, H), T["tint"]), 0.35)
        frame = ImageEnhance.Brightness(frame).enhance(1.9).convert("RGBA")
        to = lambda q: ((q[0] - box[0]) * scale, (q[1] - box[1]) * scale)
        full = [to(q) for q in pts]
        done = [to(q) for q in pts[: i0 + 1]] + [to(p)]
        wline = max(4, int(7 * scale / 1.15))

        def route(d):
            d.line(full, fill=T["route"] + (60,), width=max(3, wline // 2), joint="curve")
            if len(done) > 1:
                d.line(done, fill=T["glow"] + (255,), width=wline * 3, joint="curve")
        g, _ = glow_layer((W, H), route, 12)
        frame.alpha_composite(g)
        d = ImageDraw.Draw(frame)
        if len(done) > 1:
            d.line(done, fill=T["route"] + (255,), width=wline, joint="curve")
        # mile pins already passed
        for k, (mi_t, mi_idx, _) in enumerate(splits):
            if t >= mi_t:
                q = to(pts[int(mi_idx)])
                d.ellipse((q[0] - 16, q[1] - 16, q[0] + 16, q[1] + 16), fill=(255, 255, 255, 255), outline=T["glow"] + (255,), width=5)
                text_center(d, (q[0], q[1] - 13), str(k + 1), INTER(20, 900), (0, 0, 0))
        pulse = 1 + 0.25 * math.sin(f / FPS * 2 * math.pi * 2.2)
        hud_glow(frame, lambda dd: dd.ellipse((p_s[0] - 30 * pulse, p_s[1] - 30 * pulse, p_s[0] + 30 * pulse, p_s[1] + 30 * pulse), fill=T["glow"] + (220,)), T["glow"], 18) if (p_s := to(p)) else None
        d = ImageDraw.Draw(frame)
        d.ellipse((p_s[0] - 15, p_s[1] - 15, p_s[0] + 15, p_s[1] + 15), fill=(255, 255, 255, 255))
        # gradient scrims for legibility
        frame.alpha_composite(R["scrim"])
        d = ImageDraw.Draw(frame)
        text_center(d, (W / 2, 92), R["race_title"], INTER(38, 900), T["accent"] + (255,))
        text_center(d, (W / 2, 146), R["race_sub"], small, T["text"] + (230,))
        hud_glow(frame, lambda dd: text_center(dd, (W / 2, 210), mmss(t), big, T["glow"] + (255,)), T["glow"], 16)
        d = ImageDraw.Draw(frame)
        text_center(d, (W / 2, 210), mmss(t), big, T["text"] + (255,))
        text_center(d, (W / 2, 470), "RACE CLOCK", lab, T["text"] + (200,))
        miles = R["miles_at"](t)
        text_center(d, (W / 2 - 230, 1640), f"{miles:.2f}", ANTON(96), T["text"] + (255,))
        text_center(d, (W / 2 - 230, 1770), "MILES", lab, T["accent"] + (255,))
        text_center(d, (W / 2 + 230, 1640), R["name_short"], ANTON(96), T["text"] + (255,))
        text_center(d, (W / 2 + 230, 1770), f"BIB {R['bib']}", lab, T["accent"] + (255,))
        d.text((24, H - 40), "© OpenFreeMap © OpenMapTiles © OpenStreetMap contributors", font=tiny, fill=(255, 255, 255, 150))
        # mile split call-out: slides in, holds 1.6 s
        for k, (mi_t, _, split) in enumerate(splits):
            if t >= mi_t and k not in shown: shown[k] = f
            age = (f - shown[k]) / FPS if k in shown else -1  # seconds of video since the mile
            if 0 <= age < 1.9:
                a_in = ease(age / 0.25); a_out = 1 - ease((age - 1.55) / 0.35)
                x = W + 40 - (W - 120 + 40) * a_in
                card = Image.new("RGBA", (W - 160, 220), (0, 0, 0, 0))
                cd = ImageDraw.Draw(card)
                cd.rounded_rectangle((0, 0, W - 160, 220), 28, fill=(0, 0, 0, int(190 * a_out)), outline=T["accent"] + (int(255 * a_out),), width=6)
                cd.text((40, 26), f"MILE {k + 1}", font=ANTON(92), fill=T["accent"] + (int(255 * a_out),))
                split_txt = split + (" EST." if R.get("est") else "")
                b = cd.textbbox((0, 0), split_txt, font=ANTON(120))
                cd.text((W - 200 - (b[2] - b[0]), 14), split_txt, font=ANTON(120), fill=T["text"] + (int(255 * a_out),))
                cd.text((44, 150), "SPLIT · EVEN PACE ESTIMATE" if R.get("est") else "SPLIT", font=INTER(30, 700), fill=(255, 255, 255, int(200 * a_out)))
                frame.alpha_composite(card, (int(x - 40), 1180))
        yield frame.convert("RGB"), t


# ---------- footage ----------

def load_clip(path, t0=0.0, dur=None):
    """Decode only [t0, t0+dur] of the clip (1080p RGB frames are ~6 MB each). Returns frames, fps, t0."""
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", path],
                       capture_output=True, text=True).stdout.strip()
    a, b = p.split("/"); sfps = float(a) / float(b)
    win = ["-ss", f"{t0:.3f}"] + (["-t", f"{dur:.3f}"] if dur else [])
    raw = subprocess.run(["ffmpeg", "-v", "error"] + win + ["-i", path, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 1080, 1920, 3)
    return frames, sfps, t0


def sample(frames, sfps, t, t0=0.0):
    x = min(max((t - t0) * sfps, 0), len(frames) - 1.001)
    i = int(x); a = x - i
    if a < 0.02: return frames[i]
    return (frames[i].astype(np.float32) * (1 - a) + frames[i + 1].astype(np.float32) * a).astype(np.uint8)


def view(src, focus, k, shake=(0, 0)):
    """Vertical frame: source scaled by k with focus at screen center; blurred cover underneath."""
    img = Image.fromarray(src)
    cover = 1920 / 1080
    bgk = max(cover, k)
    bg = img.resize((int(1920 * bgk), int(1080 * bgk)), Image.BILINEAR)
    bx = int(W / 2 - focus[0] * bgk); by = int(H / 2 - focus[1] * bgk)
    bx = min(0, max(W - bg.width, bx)); by = min(0, max(H - bg.height, by))
    out = Image.new("RGB", (W, H)); out.paste(bg, (bx, by))
    if k < cover - 0.01:
        out = ImageEnhance.Brightness(out.filter(ImageFilter.GaussianBlur(28))).enhance(0.45)
        fg = img.resize((int(1920 * k), int(1080 * k)), Image.BILINEAR)
        fx = int(W / 2 - focus[0] * k); fy = int(H / 2 - focus[1] * k)
        fx = min(0, max(W - fg.width, fx)) if fg.width >= W else (W - fg.width) // 2
        out.paste(fg, (fx + int(shake[0]), fy + int(shake[1])))
    elif shake != (0, 0):
        out = ImageChops.offset(out, int(shake[0]), int(shake[1]))
    return out


def rgb_split(img, px):
    if px < 1: return img
    r, g, b = img.split()
    return Image.merge("RGB", (ImageChops.offset(r, int(px), 0), g, ImageChops.offset(b, -int(px), 0)))


class Particles:
    def __init__(self, T, seed, n=520):
        rng = np.random.default_rng(seed)
        ang = rng.uniform(0, 2 * np.pi, n)
        spd = rng.gamma(2.0, 420, n)
        self.vx, self.vy = np.cos(ang) * spd, np.sin(ang) * spd - 120
        self.size = rng.uniform(6, 26, n)
        self.life = rng.uniform(0.6, 1.8, n)
        self.col = rng.integers(0, len(T["boom"]), n)
        self.T = T

    def draw(self, age, center):
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        drag = (1 - np.exp(-2.2 * age)) / 2.2
        x = center[0] + self.vx * drag; y = center[1] + self.vy * drag + 260 * age * age
        for i in range(len(x)):
            lf = age / self.life[i]
            if lf >= 1: continue
            c = self.T["boom"][min(len(self.T["boom"]) - 1, int(self.col[i] + lf * 2.5))]
            s = self.size[i] * (1 - lf * 0.6)
            d.ellipse((x[i] - s, y[i] - s, x[i] + s, y[i] + s), fill=c + (int(255 * (1 - lf) ** 1.3),))
        return lay


def explosion(frame, age, center, T, parts):
    """age: seconds since the crossing. Flash, fireball, shockwave rings, sparks, smoke, vignette."""
    img = frame.convert("RGBA")
    if age < 1.6:
        fb = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(fb)
        rad = 120 + 900 * ease(age / 0.5)
        a = max(0, 1 - age / 1.1)
        for j, c in enumerate(T["boom"][:4]):
            r = rad * (1 - j * 0.2)
            d.ellipse((center[0] - r, center[1] - r * 0.85, center[0] + r, center[1] + r * 0.85), fill=c + (int(150 * a),))
        img.alpha_composite(fb.filter(ImageFilter.GaussianBlur(60)))
        ring = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ring)
        for k, delay in enumerate((0.0, 0.12)):
            aa = age - delay
            if 0 < aa < 0.9:
                r = 60 + 1500 * ease(aa / 0.9)
                d.ellipse((center[0] - r, center[1] - r, center[0] + r, center[1] + r), outline=(255, 255, 255, int(230 * (1 - aa / 0.9))), width=int(26 * (1 - aa / 0.9)) + 2)
        img.alpha_composite(ring.filter(ImageFilter.GaussianBlur(3)))
        sp = parts.draw(age, center)
        img.alpha_composite(sp.filter(ImageFilter.GaussianBlur(8))); img.alpha_composite(sp)
    flash = max(0.0, 1 - age / 0.28) if age >= 0 else 0
    if flash > 0:
        img.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(255 * flash))))
    return img.convert("RGB")


def vignette():
    y, x = np.ogrid[:H, :W]
    r = np.sqrt(((x - W / 2) / (W / 2)) ** 2 + ((y - H / 2) / (H / 2)) ** 2)
    a = np.clip((r - 0.55) / 0.6, 0, 1) * 200
    v = np.zeros((H, W, 4), np.uint8); v[..., 3] = a.astype(np.uint8)
    return Image.fromarray(v, "RGBA")


def finish_frames(R, T, clip):
    frames, sfps, t0 = clip
    C = R["cross_s"]; focus = R["focus"]
    parts = Particles(T, 7 + len(R["name_short"]))
    vig = vignette()
    segs = []  # (output seconds, source time fn, zoom k fn, stage)
    lead = R["footage_lead"]
    # 1) real speed from C-lead to C-0.8
    d1 = lead - 0.8
    segs.append((d1, lambda u: C - lead + u, lambda u: 0.5625 + 0.25 * ease(u / d1), "run"))
    # 2) slow 0.25x from C-0.8 to C, zooming in hard
    segs.append((3.2, lambda u: C - 0.8 + u * 0.25, lambda u: 0.8125 + 1.1 * ease(u / 3.2), "slow"))
    # 3) explosion: freeze for 1.3 s, then 0.4x drift
    segs.append((1.3, lambda u: C, lambda u: 1.9125 + 0.15 * ease(u / 1.3), "boom"))
    segs.append((1.8, lambda u: C + u * 0.4, lambda u: 2.0625 - 0.25 * ease(u / 1.8), "after"))
    segs.append((2.8, lambda u: C + 0.72 + u * 0.15, lambda u: 1.8125, "card"))
    t_clock0 = R["finish_s"] - lead
    out_t = 0.0
    rng = np.random.default_rng(3)
    for dur, srcf, kf, stage in segs:
        nfr = int(round(dur * FPS))
        for f in range(nfr):
            u = f / FPS
            st = srcf(u); k = kf(u)
            age = out_t + u - (d1 + 3.2)  # seconds since crossing in output time
            shake = (0, 0)
            if stage in ("boom", "after"):
                amp = 46 * math.exp(-age * 3.2)
                shake = (rng.normal() * amp, rng.normal() * amp)
            fx = focus[0] + R.get("focus_vx", 0) * max(0.0, st - (C - 0.5))  # follow the runner across the frame
            img = view(sample(frames, sfps, st, t0), (fx, focus[1]), k, shake)
            if stage in ("slow",):
                img = ImageEnhance.Contrast(img).enhance(1.12)
            if stage in ("boom", "after", "card"):
                center = (W / 2 + shake[0], H / 2 - 40 + shake[1])
                img = explosion(img, age, center, T, parts)
                img = rgb_split(img, 22 * math.exp(-age * 2.5))
            img = img.convert("RGBA"); img.alpha_composite(vig)
            if T["tint"] and stage != "card":
                img.alpha_composite(Image.new("RGBA", (W, H), T["tint"] + (40,)))
            d = ImageDraw.Draw(img)
            # clock: real time until crossing (slows in slow-mo), frozen at the official time after
            clock = min(R["finish_s"], t_clock0 + (st - (C - lead)))
            frozen = stage in ("boom", "after", "card")
            ctxt = mmss(R["finish_s"], True) if frozen else mmss(clock)
            if stage != "card":
                hud_glow(img, lambda dd: text_center(dd, (W / 2, 150), ctxt, ANTON(170), T["glow"] + (255,)), T["glow"], 14)
                d = ImageDraw.Draw(img)
                text_center(d, (W / 2, 150), ctxt, ANTON(170), T["text"] + (255,))
            if stage == "slow":
                a = int(255 * ease(u / 0.4))
                text_center(d, (W / 2, 1560), "FINAL STRETCH", ANTON(110), T["accent"] + (a,), 6, (0, 0, 0))
            if stage in ("boom", "after"):
                s = 1 + 2.2 * math.exp(-age * 9)
                fsz = int(220 * s)
                hud_glow(img, lambda dd: text_center(dd, (W / 2 + shake[0], 1450 - fsz * 0.3), "FINISH!", ANTON(fsz), T["glow"] + (255,)), T["glow"], 20)
                d = ImageDraw.Draw(img)
                text_center(d, (W / 2 + shake[0], 1450 - fsz * 0.3), "FINISH!", ANTON(fsz), T["text"] + (255,), 8, (0, 0, 0))
            if stage == "card":
                a = ease(u / 0.35)
                card = Image.new("RGBA", (W, H), (0, 0, 0, int(165 * a)))
                cd = ImageDraw.Draw(card)
                text_center(cd, (W / 2, 560), R["name"].upper(), INTER(64, 900), T["accent"] + (int(255 * a),))
                text_center(cd, (W / 2, 660), mmss(R["finish_s"], True), ANTON(300), T["text"] + (int(255 * a),))
                for j, line in enumerate(R["card_lines"]):
                    text_center(cd, (W / 2, 1060 + j * 92), line, INTER(54, 800), T["text"] + (int(235 * a),))
                text_center(cd, (W / 2, 1460), R["race_title"], INTER(40, 700), T["accent"] + (int(230 * a),))
                text_center(cd, (W / 2, 1520), R["race_sub"], INTER(34, 600), (255, 255, 255, int(200 * a)))
                img.alpha_composite(card)
            if T["bars"]:
                d = ImageDraw.Draw(img); d.rectangle((0, 0, W, 70), fill=(0, 0, 0, 255)); d.rectangle((0, H - 70, W, H), fill=(0, 0, 0, 255))
            yield img.convert("RGB")
        out_t += dur


# ---------- audio ----------

def synth_audio(total, cuts, path, sr=44100):
    n = int(total * sr); t = np.arange(n) / sr; a = np.zeros(n)
    rng = np.random.default_rng(11)

    def env(start, dur, attack=0.005, curve=6.0):
        e = np.zeros(n); i0 = int(start * sr); i1 = min(n, int((start + dur) * sr))
        if i0 >= n: return e
        tt = np.arange(i1 - i0) / sr
        e[i0:i1] = np.minimum(1, tt / attack) * np.exp(-curve * tt / dur)
        return e

    def lowpass(x, k):
        return np.convolve(x, np.ones(k) / k, mode="same")
    noise = rng.normal(0, 1, n)
    mapd, cross = cuts["map"], cuts["cross"]
    # drone under the map
    drone_env = np.clip(t / 1.5, 0, 1) * np.clip((cross + 0.2 - t) / 0.4, 0, 1)
    a += 0.16 * drone_env * (np.sin(2 * np.pi * 55 * t) + 0.5 * np.sin(2 * np.pi * 82.4 * t + np.sin(2 * np.pi * 0.3 * t)))
    # heartbeat speeding up until the crossing
    beat, x = 0.85, 0.3
    while x < cross - 0.3:
        for off, amp in ((0, 1.0), (0.16, 0.7)):
            a += 0.75 * amp * env(x + off, 0.16, 0.004, 5) * np.sin(2 * np.pi * 52 * t)
        x += beat; beat = max(0.38, beat * 0.95)
    # whoosh on every mile call-out and the cut to footage
    for w in cuts["whooshes"]:
        e = env(w - 0.25, 0.6, 0.25, 3)
        a += 0.5 * e * lowpass(noise, 6)
    # riser through the slow motion
    rs, re_ = cuts["slow"], cross
    rise = np.clip((t - rs) / (re_ - rs), 0, 1) * (t < re_)
    a += 0.55 * rise ** 2 * lowpass(noise, 3) + 0.25 * rise ** 2 * np.sin(2 * np.pi * (200 * t + 900 * np.clip(t - rs, 0, None) ** 2 / (re_ - rs)))
    # boom
    bt = np.clip(t - cross, 0, None)
    boom = (t >= cross) * np.exp(-bt * 1.6)
    a += 1.4 * boom * np.sin(2 * np.pi * (85 * bt - 18 * bt * bt))
    a += 0.9 * (t >= cross) * np.exp(-bt * 3.5) * lowpass(noise, 24)
    a += 0.9 * env(cross, 0.08, 0.001, 2) * noise
    # ringing, then a final hit on the card
    a += 0.05 * (t >= cross) * np.exp(-bt * 0.8) * np.sin(2 * np.pi * 3100 * t)
    a += 0.6 * env(cuts["card"], 1.2, 0.003, 4) * np.sin(2 * np.pi * 48 * t)
    a = np.tanh(a * 1.2) * 0.85
    fade = np.clip((total - t) / 0.6, 0, 1); a *= fade
    pcm = (a * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())


# ---------- main ----------

def build_runner(cfg):
    coords = json.load(open(cfg["track"]))["geometry"]["coordinates"]
    R = dict(cfg)
    fin = cfg["finish_s"]

    def hav(a, b):
        Rr = 6371000; la1, lo1, la2, lo2 = map(math.radians, (a[1], a[0], b[1], b[0]))
        return 2 * Rr * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))
    cum = [0.0]
    for i in range(len(coords) - 1): cum.append(cum[-1] + hav(coords[i], coords[i + 1]))
    fin_idx = cfg["track_finish_idx"]
    if cfg.get("est"):
        # even pace over the course: race second t -> track index with the same distance fraction
        cum_arr = np.array(cum[: int(fin_idx) + 1]); total = cum_arr[-1]
        R["index_at"] = lambda t: float(np.interp(total * min(t, fin) / fin, cum_arr, np.arange(len(cum_arr))))
        R["miles_at"] = lambda t: min(t, fin) / fin * total / 1609.344
    else:
        off = cfg["watch_offset"]
        cum_arr = np.array(cum)
        R["index_at"] = lambda t: min(max(t - off, 0), fin_idx)
        R["miles_at"] = lambda t: float(np.interp(min(max(t - off, 0), fin_idx), np.arange(len(cum_arr)), cum_arr)) / 1609.344
    splits, prev = [], 0.0
    for mi in (1, 2, 3):
        # race time when the runner reaches this mile
        lo, hi = 0.0, fin
        for _ in range(40):
            mid = (lo + hi) / 2
            if R["miles_at"](mid) < mi: lo = mid
            else: hi = mid
        if R["miles_at"](hi) < mi - 1e-6: break
        splits.append((hi, R["index_at"](hi), mmss(hi - prev))); prev = hi
    R["splits"] = splits
    return R, coords


def main():
    cfg = json.load(open(sys.argv[1])); theme = sys.argv[2]; out = sys.argv[3]
    T = THEMES[theme]
    R, coords = build_runner(cfg)
    bm, pts = basemap(coords[: int(cfg["track_finish_idx"]) + 1], T["tiles"])
    scrim = np.zeros((H, W, 4), np.uint8)
    yy = np.arange(H)[:, None]
    scrim[..., 3] = np.clip(np.maximum((560 - yy) / 560, (yy - 1420) / 500), 0, 1).repeat(W, 1) * 210
    R["scrim"] = Image.fromarray(scrim, "RGBA")
    clip = load_clip(cfg["clip"], cfg["cross_s"] - cfg["footage_lead"] - 0.2, cfg["footage_lead"] + 1.8)
    tmp_v = out + ".video.mp4"; tmp_a = out + ".wav"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", tmp_v], stdin=subprocess.PIPE)
    nmap = 0
    for fr, _ in map_frames(R, T, bm, pts):
        if T["bars"]:
            d = ImageDraw.Draw(fr); d.rectangle((0, 0, W, 70), fill=(0, 0, 0)); d.rectangle((0, H - 70, W, H), fill=(0, 0, 0))
        enc.stdin.write(fr.tobytes()); nmap += 1
    nfin = 0
    for fr in finish_frames(R, T, clip):
        enc.stdin.write(fr.tobytes()); nfin += 1
    enc.stdin.close(); enc.wait()
    mapd = nmap / FPS; lead = R["footage_lead"]
    cross = mapd + (lead - 0.8) + 3.2
    # whooshes at each mile call-out (video time) and the cut
    t_end = R["finish_s"] - lead
    wh = [mapd * s[0] / t_end for s in R["splits"] if s[0] <= t_end] + [mapd]
    total = (nmap + nfin) / FPS
    synth_audio(total, {"map": mapd, "cross": cross, "slow": mapd + lead - 0.8, "whooshes": wh, "card": cross + 1.3 + 1.8}, tmp_a)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp_v, "-i", tmp_a, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ac", "2",
                    "-movflags", "+faststart", "-shortest", out], check=True)
    os.remove(tmp_v); os.remove(tmp_a)
    print(f"wrote {out}: {total:.1f}s ({nmap} map + {nfin} finish frames), splits {[s[2] for s in R['splits']]}")


if __name__ == "__main__":
    main()
