"""Renders one puzzle into a 1080x1920 Short.

Timeline (voice-first: every beat is as long as its voice line):
  intro   logo pop + channel name                    ~1.2 s
  hook    level badge drops in, hook line            voice
  puzzle  card with the puzzle text                  voice
  timer   "pause and comment" + countdown ring       level timer (ticks)
  reveal  answer + one-line reason (chime)           voice
  outro   end card "Follow for tomorrow's puzzle"    voice
"""
import io
import math
import re
import subprocess
import wave

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from common import FPS, H, OUT, SFX, TEMPLATES, W, font, hex_rgb
from visuals import emoji_png, inline_emoji, pick_emojis, sequence, strip_sequence, visual_plan
from equations import is_equation, row_heights, row_image
from diagrams import draw as draw_diagram, has_diagram

SR = 48000
WHITE = (255, 255, 255)
SOFT = (210, 220, 250)


# ---------- helpers ----------
def ease_out(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def back_out(x):
    x = max(0.0, min(1.0, x))
    c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def wrap(text, fnt, width):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if fnt.getlength(trial) <= width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def fit_text(text, weight, max_w, max_h, start=72, minimum=38, spacing=1.32):
    for size in range(start, minimum - 1, -2):
        f = font(weight, size)
        lines = wrap(text, f, max_w)
        if len(lines) * size * spacing <= max_h:
            return f, lines, size
    f = font(weight, minimum)
    return f, wrap(text, f, max_w), minimum


def text_layer(lines, fnt, size, color, width, spacing=1.32, align="center"):
    lh = int(size * spacing)
    im = Image.new("RGBA", (width, lh * len(lines) + 10), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, ln in enumerate(lines):
        x = width // 2 if align == "center" else 0
        d.text((x, i * lh + lh // 2), ln, font=fnt, fill=color, anchor="mm" if align == "center" else "lm")
    return im


def paste(base, layer, x, y, alpha=1.0, scale=1.0):
    if alpha <= 0:
        return
    if scale != 1.0:
        layer = layer.resize((max(1, int(layer.width * scale)), max(1, int(layer.height * scale))), Image.BICUBIC)
    if alpha < 1.0:
        a = layer.getchannel("A").point(lambda v: int(v * alpha))
        layer = layer.copy()
        layer.putalpha(a)
    base.alpha_composite(layer, (int(x - layer.width / 2), int(y - layer.height / 2)))


# ---------- motion graphics ----------
PALETTE = [(46, 196, 182), (255, 183, 3), (155, 93, 229), (255, 92, 138), (90, 200, 250), (255, 255, 255)]


def make_confetti(seed, n=90, origin=(540, 760), fan=(-math.pi, 0)):
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        ang = rng.uniform(*fan)                 # upward fan
        spd = rng.uniform(900, 2100)
        out.append({"x": origin[0], "y": origin[1], "vx": math.cos(ang) * spd * rng.uniform(0.5, 1.0),
                    "vy": math.sin(ang) * spd, "rot": rng.uniform(0, 360), "vr": rng.uniform(-600, 600),
                    "w": int(rng.integers(14, 26)), "h": int(rng.integers(8, 14)),
                    "c": PALETTE[int(rng.integers(0, len(PALETTE)))]})
    return out


def draw_confetti(frame, parts, age):
    if age < 0 or age > 2.6:
        return
    layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    alpha = int(255 * max(0.0, min(1.0, (2.6 - age) / 0.8)))
    for q in parts:
        drag = (1 - math.exp(-2.2 * age)) / 2.2
        x = q["x"] + q["vx"] * drag
        y = q["y"] + q["vy"] * drag + 0.5 * 1400 * age * age * 0.55
        if not (-40 < x < W + 40 and -40 < y < H + 40):
            continue
        piece = Image.new("RGBA", (q["w"], q["h"]), (*q["c"], alpha))
        piece = piece.rotate(q["rot"] + q["vr"] * age, expand=True, resample=Image.BICUBIC)
        layer.alpha_composite(piece, (int(x), int(y)))
    frame.alpha_composite(layer)


def burst(frame, cx, cy, p, color, max_r=900):
    """expanding light ring + soft flash, p in 0..1"""
    if not 0 <= p <= 1:
        return
    layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    r = max_r * ease_out(p)
    a = int(200 * (1 - p))
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(*color, a), width=int(10 + 30 * (1 - p)))
    r2 = r * 0.55
    d.ellipse((cx - r2, cy - r2, cx + r2, cy + r2), fill=(*color, int(70 * (1 - p))))
    frame.alpha_composite(layer)


def rays(frame, cx, cy, tt, color, alpha):
    if alpha <= 0:
        return
    layer = Image.new("RGBA", (1400, 1400), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for k in range(12):
        a0 = math.radians(k * 30 + tt * 25)
        a1 = a0 + math.radians(9)
        d.polygon([(700, 700), (700 + 900 * math.cos(a0), 700 + 900 * math.sin(a0)),
                   (700 + 900 * math.cos(a1), 700 + 900 * math.sin(a1))], fill=(*color, int(38 * alpha)))
    frame.alpha_composite(layer, (int(cx - 700), int(cy - 700)))


def make_rain(seed, n=110):
    rng = np.random.default_rng(seed)
    return [{"x": rng.uniform(0, W), "y": rng.uniform(-900, -40), "v": rng.uniform(380, 700), "ph": rng.uniform(0, 6.3),
             "w": int(rng.integers(14, 24)), "h": int(rng.integers(8, 13)), "rot": rng.uniform(0, 360),
             "vr": rng.uniform(-400, 400), "c": PALETTE[int(rng.integers(0, len(PALETTE)))]} for _ in range(n)]


def draw_rain(frame, rain, age, life=3.2):
    if age < 0 or age > life:
        return
    layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    alpha = int(255 * max(0.0, min(1.0, (life - age) / 0.7)))
    for q in rain:
        y = q["y"] + q["v"] * age
        if not -40 < y < H + 40:
            continue
        x = q["x"] + 40 * math.sin(age * 3 + q["ph"])
        piece = Image.new("RGBA", (q["w"], q["h"]), (*q["c"], alpha))
        piece = piece.rotate(q["rot"] + q["vr"] * age, expand=True, resample=Image.BICUBIC)
        layer.alpha_composite(piece, (int(x), int(y)))
    frame.alpha_composite(layer)


def radial_glow(frame, cx, cy, r, color, alpha):
    if alpha <= 0:
        return
    g = Image.new("RGBA", (int(r * 2), int(r * 2)), (0, 0, 0, 0))
    ImageDraw.Draw(g).ellipse((r * 0.3, r * 0.3, r * 1.7, r * 1.7), fill=(*color, int(255 * alpha)))
    g = g.filter(ImageFilter.GaussianBlur(r * 0.25))
    frame.alpha_composite(g, (int(cx - r), int(cy - r)))


class JigsawGlow:
    """Lights up the jigsaw lines of the background: a diagonal light sweep plus three roaming glows."""

    def __init__(self, bg, accent, scale=0.5):
        g = np.asarray(bg.convert("L"), dtype=np.float32)
        blur = np.asarray(bg.convert("L").filter(ImageFilter.GaussianBlur(10)), dtype=np.float32)
        m = np.clip((g - blur - 1.5) / 6.0, 0, 1)
        self.scale = scale
        small = Image.fromarray((m * 255).astype(np.uint8)).resize(
            (int(bg.width * scale), int(bg.height * scale)), Image.BILINEAR)
        self.mask = np.asarray(small, dtype=np.float32) / 255
        self.accent = accent
        h, w = int(H * scale), int(W * scale)
        self.yy, self.xx = np.mgrid[0:h, 0:w].astype(np.float32) / scale

    def overlay(self, tt, ox, oy):
        sc = self.scale
        x0, y0 = int(ox * sc), int(oy * sc)
        h, w = self.xx.shape
        m = self.mask[y0:y0 + h, x0:x0 + w]
        diag = self.xx * 0.55 + self.yy * 0.85
        pos = -400 + ((tt * 420) % 2900)
        light = 0.8 * np.exp(-((diag - pos) ** 2) / (2 * 110 ** 2))
        for k in range(3):
            cx = W / 2 + 380 * math.sin(tt * 0.45 + k * 2.1)
            cy = H / 2 + 700 * math.sin(tt * 0.31 + k * 1.3)
            light += 0.45 * np.exp(-((self.xx - cx) ** 2 + (self.yy - cy) ** 2) / (2 * 170 ** 2))
        a = np.clip(m * light * 255 * 0.75, 0, 150).astype(np.uint8)
        rgba = np.zeros((h, w, 4), dtype=np.uint8)
        rgba[..., 0], rgba[..., 1], rgba[..., 2] = self.accent
        rgba[..., 3] = a
        return Image.fromarray(rgba, "RGBA").resize((W, H), Image.BILINEAR)


def make_dust(seed, n=38):
    rng = np.random.default_rng(seed)
    return [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(2, 6), rng.uniform(15, 45), rng.uniform(0, 6.3))
            for _ in range(n)]


def draw_dust(frame, dust, tt):
    layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for x, y, r, spd, ph in dust:
        yy = (y - spd * tt) % H
        xx = x + 18 * math.sin(tt * 0.6 + ph)
        a = int(90 + 80 * math.sin(tt * 2 + ph))
        d.ellipse((xx - r, yy - r, xx + r, yy + r), fill=(255, 255, 255, max(0, a)))
    frame.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1.2)))


def star(size, color=(255, 230, 120)):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c, r, k = size / 2, size / 2, size / 9
    d.polygon([(c, 0), (c + k, c - k), (size, c), (c + k, c + k), (c, size), (c - k, c + k), (0, c), (c - k, c - k)],
              fill=(*color, 255))
    return im


def pill(text, fnt, fill, fg=(255, 255, 255), pad=(46, 22)):
    w = int(fnt.getlength(text)) + pad[0] * 2
    h = fnt.size + pad[1] * 2
    im = Image.new("RGBA", (w + 16, h + 16), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((8, 14, w + 8, h + 14), h // 2, fill=(0, 0, 0, 90))
    d.rounded_rectangle((8, 8, w + 8, h + 8), h // 2, fill=(*fill, 255))
    d.text((8 + w // 2, 8 + h // 2), text, font=fnt, fill=fg, anchor="mm")
    return im


def shine(layer, p):
    """diagonal light sweep across a layer, p in 0..1"""
    if not 0 <= p <= 1:
        return layer
    w, h = layer.size
    band = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(band)
    x = -w * 0.6 + p * w * 2.2
    d.polygon([(x, 0), (x + w * 0.22, 0), (x + w * 0.22 - h * 0.5, h), (x - h * 0.5, h)], fill=150)
    mask = Image.composite(band, Image.new("L", (w, h), 0), layer.getchannel("A"))
    out = layer.copy()
    out.alpha_composite(Image.merge("RGBA", (Image.new("L", (w, h), 255),) * 3 + (mask,)))
    return out


def word_layout(text, fnt, size, max_w, spacing=1.3, icon_w=None):
    """Centered word positions: list of (word, x_center, y_offset, width). icon_w(word) adds room for an icon."""
    icon_w = icon_w or (lambda w: 0)
    space = fnt.getlength(" ")
    wid = lambda w: fnt.getlength(w) + icon_w(w)
    lines, line = [], []
    for w in text.split():
        trial = line + [w]
        if sum(wid(x) for x in trial) + space * (len(trial) - 1) <= max_w or not line:
            line = trial
        else:
            lines.append(line)
            line = [w]
    if line:
        lines.append(line)
    lh = size * spacing
    out = []
    for li, words in enumerate(lines):
        total = sum(wid(w) for w in words) + space * (len(words) - 1)
        x = -total / 2
        for w in words:
            wl = wid(w)
            out.append((w, x + wl / 2, li * lh - (len(lines) - 1) * lh / 2, wl))
            x += wl + space
    return out


def is_key(word):
    return bool(re.search(r"[\d$%]", word))


_BRAIN = {}


def countdown(tt, start, secs, accent):
    """Brain-shaped countdown: the brain is full of colour and drains as time runs out,
    with a moving liquid surface, jigsaw lines and a bouncing number. Red + shake for the last 3."""
    if not _BRAIN:
        _BRAIN["mask"] = Image.open(TEMPLATES / "brain_mask.png").convert("L")
        _BRAIN["lines"] = Image.open(TEMPLATES / "brain_lines.png").convert("RGBA")
    mask, lines = _BRAIN["mask"], _BRAIN["lines"]
    size = mask.width
    el = tt - start
    remaining = max(0.0, secs - el)
    frac = remaining / secs
    hot = 0 < remaining <= 3
    col = (255, 77, 94) if hot else accent
    beat = 1 - min(1.0, (el % 1.0) / 0.5)
    pad = 60
    im = Image.new("RGBA", (size + 2 * pad, size + 2 * pad), (0, 0, 0, 0))
    # glow behind the brain, pulsing every second
    glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    glow.paste(Image.new("RGBA", mask.size, (*col, int(110 + 90 * beat))), (pad, pad), mask)
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(28 + 10 * beat)))
    # empty brain
    body = Image.new("RGBA", mask.size, (14, 18, 44, 240))
    # liquid: level drops as time runs out, surface waves
    liquid = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(liquid)
    level = size * (1 - frac) + 10
    pts = [(x, level + 10 * math.sin(x / 38 + el * 5) + 5 * math.sin(x / 17 - el * 7)) for x in range(0, size + 8, 8)]
    ld.polygon(pts + [(size, size), (0, size)], fill=(*col, 255))
    # lighter band near the surface for depth
    ld.line(pts, fill=tuple(min(255, c + 70) for c in col) + (255,), width=10)
    # bubbles rising
    for k in range(7):
        bx = (k * 73 + 40) % (size - 60) + 30
        by = size - ((el * 120 + k * 61) % max(1, size - level + 1))
        if by > level + 15:
            r = 5 + k % 3 * 3
            ld.ellipse((bx - r, by - r, bx + r, by + r), outline=(255, 255, 255, 140), width=3)
    body.alpha_composite(liquid)
    im.paste(body, (pad, pad), mask)
    im.alpha_composite(lines, (pad, pad))
    d = ImageDraw.Draw(im)
    c = im.width / 2
    cy = im.height / 2 + 10
    if remaining > 0:
        n = int(math.ceil(remaining))
        ph = 1 - (remaining - (n - 1))
        sc = 1 + 0.45 * max(0.0, 1 - ph / 0.25)
        f = font("Display", int(220 * sc))
        d.text((c + 7, cy + 13), str(n), font=f, fill=(0, 0, 0, 140), anchor="mm")
        d.text((c, cy + 4), str(n), font=f, fill=(255, 255, 255, 255), anchor="mm", stroke_width=6,
               stroke_fill=(14, 18, 44, 255))
    else:
        f = font("Display", 92)
        d.text((c, cy - 45), "TIME'S", font=f, fill=(*col, 255), anchor="mm", stroke_width=6, stroke_fill=(14, 18, 44, 255))
        d.text((c, cy + 50), "UP!", font=f, fill=(255, 255, 255, 255), anchor="mm", stroke_width=6,
               stroke_fill=(14, 18, 44, 255))
    shake = math.sin(el * 70) * 10 if hot and (el % 1.0) < 0.3 else 0
    return im, shake


# ---------- audio ----------
def read_audio(path):
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.int16).astype(np.float32) / 32768


def tpl():
    import json
    from common import ROOT
    return json.loads((ROOT / "config" / "template.json").read_text(encoding="utf-8"))


def mix(total, events, bed_gain=None):
    bed_gain = tpl().get("music_bed_gain", 0.10) if bed_gain is None else bed_gain
    track = np.zeros(int(total * SR) + SR, dtype=np.float32)
    bed = read_audio(SFX / "bed.wav")
    n = len(track)
    reps = int(math.ceil(n / len(bed)))
    bedfull = np.tile(bed, reps)[:n] * bed_gain
    fade = np.ones(n, dtype=np.float32)
    f = int(1.5 * SR)
    fade[:f] = np.linspace(0, 1, f)
    end = int(total * SR)
    fade[end - f:end] = np.linspace(1, 0, f)
    fade[end:] = 0
    voice_mask = np.zeros(n, dtype=np.float32)
    for t, clip, gain, is_voice in events:
        s = int(t * SR)
        e = min(n, s + len(clip))
        track[s:e] += clip[: e - s] * gain
        if is_voice:
            voice_mask[s:e] = 1
    # duck the music under the voice
    k = int(0.25 * SR)
    smooth = np.convolve(voice_mask, np.ones(k) / k, mode="same")
    track += bedfull * fade * (1 - 0.55 * smooth)
    peak = np.max(np.abs(track)) or 1
    track = track / max(1.0, peak / 0.95)
    return track[:end]


def write_wav(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


# ---------- render ----------
def host_frames(host, clip_name, accent):
    """Extracts a host clip into round, ringed frames (24 fps source). Returns (list of paths, fps)."""
    import tempfile
    from pathlib import Path
    c = host["clips"][clip_name]
    ROOT = Path(__file__).resolve().parent.parent
    d_ = host["diameter"]
    tmp = Path(tempfile.mkdtemp(prefix=f"host_{clip_name}_"))
    x, y, w, h = c["crop"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(ROOT / c["file"]), "-vf",
                    f"crop={w}:{h}:{x}:{y},scale={d_}:{d_}:flags=lanczos", str(tmp / "f%04d.png")], check=True)
    files = sorted(tmp.glob("f*.png"))
    r = host.get("ring", 12)
    size = d_ + 2 * r
    mask = Image.new("L", (d_ * 4, d_ * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, d_ * 4 - 1, d_ * 4 - 1), fill=255)
    mask = mask.resize((d_, d_), Image.LANCZOS)
    ring = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(ring).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    ring = ring.resize((size, size), Image.LANCZOS)
    shadow = Image.new("RGBA", (size + 80, size + 80), (0, 0, 0, 0))
    shadow.paste(Image.new("RGBA", (size, size), (0, 0, 0, 150)), (40, 46), ring)
    shadow = shadow.filter(ImageFilter.GaussianBlur(16))
    out = []
    for f in files:
        im = shadow.copy()
        im.paste(Image.new("RGBA", (size, size), (*accent, 255)), (40, 40), ring)
        im.paste(Image.open(f).convert("RGBA"), (40 + r, 40 + r), mask)
        im.save(f)
        out.append(f)
    return out, 24.0


def render(puzzle, level_cfg, level_no, voices, out_path, emojis=None, plan=None, timeline=None, host=None):
    from common import screen_puzzle
    puzzle = screen_puzzle(puzzle)
    """voices: dict hook/puzzle/prompt/reveal/outro -> (mp3 path, duration)."""
    accent = hex_rgb(level_cfg["accent"])
    bg = Image.open(TEMPLATES / "background.png").convert("RGBA")
    logo = Image.open(TEMPLATES / "logo.png").convert("RGBA")
    badge = Image.open(TEMPLATES / f"badge_{level_no}.png").convert("RGBA")
    card = Image.open(TEMPLATES / "card.png").convert("RGBA")
    end_card = Image.open(TEMPLATES / "end_card.png").convert("RGBA")

    # beats
    timer_s = level_cfg["timer_s"]
    beats = []
    t = 0.0

    def beat(name, dur):
        nonlocal t
        beats.append((name, t, t + dur))
        t += dur

    T = tpl()
    # no logo intro: the reel opens on the hook (first-second retention); branding lives in the outro
    beat("hook", voices["hook"][1] + 0.35)
    beat("puzzle", voices["puzzle"][1] + 0.5)
    cd_delay = voices["prompt"][1] + T["timings_s"]["countdown_after_prompt"]               # countdown starts after the "pause and comment" line
    beat("timer", cd_delay + timer_s + 0.4)
    beat("reveal", voices["reveal_intro"][1] + 0.5 + voices["reveal"][1] + 0.9)
    beat("outro", max(T["timings_s"]["outro_min"], voices["outro"][1] + 1.0))
    total = t
    span = {n: (a, b) for n, a, b in beats}

    # static layers
    title = text_layer(["CURIOUS MINDS", "PUZZLES"], font("Bold", 64), 64, WHITE, 900, 1.15)
    hook_f, hook_lines, hook_size = fit_text(level_cfg["hook"].replace("...", "…"), "Display", 880, 420, 130, 80)
    hook_layer = text_layer(hook_lines, hook_f, hook_size, accent, 960)
    plan = plan or {"emojis": emojis, "answer_emoji": None, "title": None}
    if plan.get("emojis") is None:
        plan = visual_plan(puzzle)
    emojis = plan["emojis"]
    dust = make_dust(sum(ord(c) for c in puzzle["id"]))
    jig = JigsawGlow(bg, tuple(min(255, int(c * 0.6 + 255 * 0.4)) for c in accent))
    # typewriter title for the hook (falls back to the level hook line)
    title = (plan.get("title") or (plan.get("hook_text") or level_cfg["hook"]).replace("...", "").replace("…", "")).upper()
    tsz = 150
    while True:
        tfnt = font("Display", tsz)
        tlines = wrap(title, tfnt, 900)
        if len(tlines) <= 3 or tsz <= 90:
            break
        tsz -= 10
    title_chars = []                              # (char, x, y, colour), first word in accent
    tlh = tsz * 1.02
    for li, ln in enumerate(tlines):
        x = W / 2 - tfnt.getlength(ln) / 2
        y = 900 + (li - (len(tlines) - 1) / 2) * tlh
        for ci, ch in enumerate(ln):
            colr = accent if (li == 0 and ci < len(ln.split(" ")[0])) else WHITE
            cw = tfnt.getlength(ch)
            title_chars.append((ch, x + cw / 2, y, colr))
            x += cw
    tchar_cache = {}
    hook_small = text_layer([plan.get("hook_text") or level_cfg["hook"].replace("...", "…")], font("Round", 56), 56, SOFT, 1000)
    ans_em = emoji_png(plan.get("answer_emoji") or "💡", 260)
    gold = (255, 196, 40)
    ans_pill = pill("ANSWER", font("Display", 60), gold, (20, 24, 48), (54, 16))
    sparkle_img = star(54)
    eq = is_equation(puzzle)                      # picture-equation puzzle: rows of pictures, no text on screen
    eq_rows = [row_image(r, row_heights(len(puzzle["rows"])), accent) for r in puzzle["rows"]] if eq else []
    dia = has_diagram(puzzle)                     # picture puzzle drawn from the diagram template (diagrams.py)
    dia_img = draw_diagram(puzzle["diagram"], accent, 920, 560) if dia else None
    ans_dia = (draw_diagram(puzzle["answer_diagram"], accent, 900, 340, base=puzzle["diagram"])
               if dia and isinstance(puzzle.get("answer_diagram"), dict) else None)
    seq = None if (eq or dia) else sequence(puzzle["puzzle"])
    emojis = [] if (seq or eq or dia) else (emojis if emojis is not None else pick_emojis(puzzle))
    em_imgs = [im for im in (emoji_png(e, 190) for e in emojis) if im is not None][:3]
    has_art = bool(seq or em_imgs)
    text_h = 340 if dia else (470 if has_art else 760)
    ptext = "" if eq else (strip_sequence(puzzle["puzzle"]) if seq else puzzle["puzzle"])
    psize = 84 if seq else 76
    while True:                                   # largest size whose layout fits the card
        pf = font("Round", psize)
        icon_w = (lambda w, s=psize: int(s * 1.0) + 10 if inline_emoji(w) else 0)
        words = word_layout(ptext, pf, psize, 850, 1.3, icon_w)
        rows = len({round(wy) for _, _, wy, _ in words})
        if rows * psize * 1.3 <= text_h or psize <= 40:
            break
        psize -= 4
    # when each word is spoken, approximated by its share of the characters (numbers read longer)
    weights = [max(2, len(w)) * (2.2 if re.search(r"\d", w) else 1.0) + (3 if w[-1:] in ".?!," else 0)
               for w, *_ in words]
    word_starts, acc = [], 0.0
    for wgt in weights:
        word_starts.append(acc / sum(weights))
        acc += wgt
    if seq:                                       # the sequence is read before the question
        word_starts = [0.55 + 0.45 * x for x in word_starts]
    word_cache = {}
    for w, *_ in words:
        if w not in word_cache:
            col = accent if is_key(w) else WHITE
            layer = text_layer([w], pf, psize, col, int(pf.getlength(w)) + 40, 1.3)
            shadow = Image.new("RGBA", layer.size, (6, 8, 24, 0))
            shadow.putalpha(layer.getchannel("A").filter(ImageFilter.GaussianBlur(7)).point(lambda v: int(v * 0.95)))
            sl = Image.new("RGBA", layer.size, (0, 0, 0, 0))
            sl.alpha_composite(shadow, (0, 0))
            sl.alpha_composite(shadow, (3, 5))
            sl.alpha_composite(layer)
            layer = sl
            em = inline_emoji(w)
            ic = emoji_png(em, int(psize * 1.0)) if em else None
            if ic is not None:
                comb = Image.new("RGBA", (ic.width + 10 + layer.width - 40, max(ic.height, layer.height)), (0, 0, 0, 0))
                comb.alpha_composite(ic, (0, (comb.height - ic.height) // 2))
                comb.alpha_composite(layer, (ic.width + 10 - 20, (comb.height - layer.height) // 2))
                layer = comb
            word_cache[w] = layer
    tiles = []
    if seq:
        tf2 = font("Display", 76 if len(seq) <= 6 else 62)
        tw = 128 if len(seq) <= 6 else 112
        for item in seq:
            t = Image.new("RGBA", (tw + 12, tw + 18), (0, 0, 0, 0))
            td = ImageDraw.Draw(t)
            td.rounded_rectangle((6, 12, tw + 6, tw + 12), 26, fill=(0, 0, 0, 90))
            q = item == "?"
            td.rounded_rectangle((6, 6, tw + 6, tw + 6), 26, fill=(*accent, 255) if q else (255, 255, 255, 245))
            td.text((6 + tw / 2, 6 + tw / 2 + 4), item, font=tf2, fill=(20, 24, 48) if not q else WHITE, anchor="mm")
            tiles.append(t)
    prompt_layer = pill("PAUSE  &  COMMENT", font("Display", 56), (255, 255, 255), (20, 24, 48), (50, 22))
    ans_label = text_layer(["ANSWER"], font("Display", 64), 64, accent, 600)
    shown_answer = re.sub(r"\$0?\.(\d{2})\b", lambda m: f"{int(m.group(1))} cents", puzzle["answer"])
    af, alines, asize = fit_text(shown_answer, "Display", 840, 230, 130, 60, 1.1)
    ans_layer = text_layer(alines, af, asize, WHITE, 900, 1.15)
    rf, rlines, rsize = fit_text(puzzle["reason"], "Round", 820, 280, 46, 30, 1.3)
    reason_layer = text_layer(rlines, rf, rsize, SOFT, 900, 1.35)
    handle = text_layer(["@CuriousMindsPuzzle"], font("Medium", 34), 34, (170, 180, 220), 700)
    small_logo = logo.resize((92, 92), Image.LANCZOS)
    hostf = host_frames(host, host["timer_clip"], accent) if host else None
    top_logo = logo.resize((host["top_logo"]["size"],) * 2, Image.LANCZOS) if host else None
    brand_logo = logo.resize((190, 190), Image.LANCZOS)            # outro brand lockup: logo + name + handle
    brand_name = text_layer(["CURIOUS MINDS"], font("Display", 66), 66, WHITE, 640)
    brand_sub = text_layer(["P U Z Z L E S"], font("Medium", 34), 34, accent, 640)
    LOOP = T["timings_s"].get("loop_crossfade", 0.6)              # last seconds blend back into the first frame
    H0 = 1.6                                                      # hook animations start already settled
    first_frame = None
    did_layer = text_layer(["Did you", "get it?"], font("Display", 150), 150, WHITE, 1000, 1.0)
    follow_btn = pill("+  FOLLOW", font("Display", 76), accent, (20, 24, 48), (70, 28))
    daily_layer = text_layer(["A new puzzle every day", "7 PM Dubai"], font("Medium", 46), 46, SOFT, 1000, 1.3)
    comment_layer = pill("Comment your answer below", font("Medium", 38), (255, 255, 255), (30, 34, 70), (40, 18))
    seed = sum(ord(c) for c in puzzle["id"])
    cannon = lambda sd, ox, fan: [dict(q, vx=q["vx"] * 1.25, vy=q["vy"] * 1.5) for q in make_confetti(sd, 110, (ox, H + 20), fan)]
    confetti_reveal = (cannon(seed, 40, (-math.pi / 2 - 0.05, -math.pi / 2 + 0.55)) +
                       cannon(seed + 3, W - 40, (-math.pi / 2 - 0.55, -math.pi / 2 + 0.05)))
    rain_reveal = make_rain(seed + 11)
    gold_rays = (255, 196, 40)
    confetti_outro = make_confetti(seed + 7, 120, (540, 1000))

    card_cy = 860
    frames_for_review = {}
    review_times = {"hook": (span["hook"][0] + span["hook"][1]) / 2, "puzzle": span["puzzle"][1] - 0.2,
                    "timer": (span["timer"][0] + span["timer"][1]) / 2, "reveal": span["reveal"][1] - 0.3,
                    "outro": span["outro"][1] - LOOP - 0.3}

    OUT.mkdir(exist_ok=True)
    silent = OUT / f"{puzzle['id']}_video.mp4"
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                            "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    nframes = int(math.ceil(total * FPS))
    for i in range(nframes):
        tt = i / FPS
        ox = 60 + 40 * math.sin(tt * 0.35)
        oy = 120 - 100 * (tt / total)
        frame = bg.crop((int(ox), int(oy), int(ox) + W, int(oy) + H)).copy()
        frame.alpha_composite(jig.overlay(tt, int(ox), int(oy)))
        base = frame.copy() if tt > total - LOOP - 0.05 else None   # clean background, for the loop's dip
        if tt < span["puzzle"][0] + 0.4:                       # rays only behind the title hook
            rays(frame, W / 2, 900, tt * 0.6, accent, 0.45 * (1 - ease_out((tt - span["puzzle"][0]) / 0.4)))
        draw_dust(frame, dust, tt)

        if tt >= span["hook"][0] and tt < span["outro"][0]:
            bp = ease_out((tt - span["hook"][0] + H0) / 0.45)
            paste(frame, badge, W / 2 + (60 if host else 0), 150 + (1 - bp) * -120, bp)
            if host:                                       # brand logo at the top, beside the level badge
                lx, ly = host["top_logo"]["xy"]
                paste(frame, top_logo, lx, ly + (1 - bp) * -120, bp)

        a, b = span["hook"]
        if a <= tt < b + 0.3:
            fade = 1 - ease_out((tt - b + 0.1) / 0.35)
            hp = ease_out((tt - a + H0) / 0.35)
            paste(frame, hook_small, W / 2, 900 - len(tlines) * tlh / 2 - 90, hp * fade)
            per = min(0.06, max(0.025, (b - a - 0.5) * 0.6 / max(1, len(title_chars))))
            for k, (ch, cx, cyy, colr) in enumerate(title_chars):
                cp = back_out((tt - a + H0 - 0.15 - k * per) / 0.25)
                if cp <= 0 or ch == " ":
                    continue
                key = (ch, colr)
                if key not in tchar_cache:
                    tchar_cache[key] = text_layer([ch], tfnt, tsz, colr, int(tfnt.getlength(ch)) + 60, 1.0)
                paste(frame, tchar_cache[key], cx, cyy - 40 * (1 - min(1, cp)), min(1, cp) * fade,
                      max(0.01, 0.5 + 0.5 * min(1.15, cp)))

        a, _ = span["puzzle"]
        _, rend = span["timer"]
        if a <= tt < rend + 0.25:
            p = ease_out((tt - a) / 0.45)
            fade = 1 - ease_out((tt - rend) / 0.25)
            in_timer = tt >= span["timer"][0]
            lift = 220 * ease_out((tt - span["timer"][0]) / 0.5) if in_timer else 0
            cy = card_cy - lift
            art_y = cy - 330
            text_cy = cy + (-120 if seq else (190 if dia else (110 if has_art else 0)))
            if dia_img is not None:                   # diagram pops in, then breathes gently while it is read
                dp = back_out((tt - a - 0.15) / 0.5)
                if dp > 0:
                    breathe = 1 + 0.012 * math.sin(tt * 2.2)
                    paste(frame, dia_img, W / 2, cy - 300 + 6 * math.sin(tt * 1.6), min(1, dp) * fade,
                          max(0.01, min(1.06, dp)) * breathe)
            if tiles:
                n = len(tiles)
                gapx = tiles[0].width + 14
                x0 = W / 2 - (n - 1) * gapx / 2
                for k, tl in enumerate(tiles):
                    step = max(0.22, voices["puzzle"][1] * 0.5 / n)
                    tp = back_out((tt - a - 0.25 - k * step) / 0.4)
                    if tp <= 0:
                        continue
                    bob = 8 * math.sin(tt * 3 + k) if seq[k] == "?" else 0
                    sc = (1 + 0.08 * math.sin(tt * 6)) if seq[k] == "?" and tt > a + 0.25 + n * step else 1
                    paste(frame, tl, x0 + k * gapx, art_y + bob, min(1, tp) * fade, max(0.01, min(1.2, tp)) * sc)
            if eq_rows:                           # rows drop in one by one while the voice reads
                n = len(eq_rows)
                step = row_heights(n) + 42
                y0 = cy - 40 - (n - 1) * step / 2
                st = max(0.35, voices["puzzle"][1] * 0.75 / n)
                for k, ri in enumerate(eq_rows):
                    rp = back_out((tt - a - 0.2 - k * st) / 0.45)
                    if rp <= 0:
                        continue
                    last = k == n - 1
                    sc = (1 + 0.035 * math.sin(tt * 5)) if last and tt > a + 0.65 + k * st else 1
                    paste(frame, ri, W / 2 + (1 - min(1, rp)) * (-160 if k % 2 else 160), y0 + k * step,
                          min(1, rp) * fade, max(0.01, min(1.1, rp)) * sc)
            for k, im_e in enumerate(em_imgs):
                n = len(em_imgs)
                ep = back_out((tt - a - 0.2 - k * 0.18) / 0.45)
                if ep <= 0:
                    continue
                ex = W / 2 + (k - (n - 1) / 2) * 230
                bob = 12 * math.sin(tt * 2.4 + k * 1.7)
                rot = 6 * math.sin(tt * 1.8 + k)
                paste(frame, im_e.rotate(rot, resample=Image.BICUBIC, expand=True), ex, art_y + bob,
                      min(1, ep) * fade, max(0.01, min(1.15, ep)))
            # words appear in step with the voice
            vdur = max(1.0, voices["puzzle"][1])
            t0 = a + 0.2
            for k, (w, wx, wy, _) in enumerate(words):
                wt = t0 + vdur * 0.95 * word_starts[k]
                wp = ease_out((tt - wt) / 0.22)
                if wp <= 0:
                    continue
                pop = 1 + (0.25 * (1 - wp) if is_key(w) else 0)
                paste(frame, word_cache[w], W / 2 + wx, text_cy + wy + 26 * (1 - wp), wp * fade, pop)

        a, b = span["timer"]
        if a <= tt < b + 0.2:
            p = ease_out((tt - a) / 0.4)
            fade = 1 - ease_out((tt - b) / 0.2)
            pp = back_out((tt - a) / 0.4)
            ring, shake = countdown(max(tt, a + cd_delay), a + cd_delay, timer_s, accent)
            if host:                                       # host thinks (left) while the brain timer runs (right)
                paste(frame, prompt_layer, W / 2, host["prompt_y"], min(1, max(0, pp)) * fade, max(0.01, pp))
                tx, ty = host["timer_xy"]
                paste(frame, ring, tx + shake, ty, p * fade, host["timer_scale"] * (0.6 + 0.4 * back_out((tt - a) / 0.5)))
                files, hfps = hostf
                hp = back_out((tt - a - 0.15) / 0.45)
                if hp > 0:
                    him = Image.open(files[int((tt - a) * hfps) % len(files)]).convert("RGBA")
                    hx, hy = host["host_xy"]
                    paste(frame, him, hx, hy, min(1, hp) * fade, max(0.01, min(1.08, hp)))
            else:
                paste(frame, prompt_layer, W / 2, 1230, min(1, max(0, pp)) * fade, max(0.01, pp))
                paste(frame, ring, W / 2 + shake, 1610, p * fade, 1.0 * (0.6 + 0.4 * back_out((tt - a) / 0.5)))

        a, b = span["reveal"]
        if a <= tt < b + 0.3:
            ans_t = a + 0.35 + voices["reveal_intro"][1] + 0.15
            fade = 1 - ease_out((tt - b) / 0.3)
            ce = tt - ans_t                                       # celebration clock (0 = answer appears)
            if ce >= 0:
                ray_fade = 1 - ease_out((tt - (span["outro"][0] - 0.5)) / 0.4)   # gone before the outro rays
                rays(frame, W / 2, 760, tt * 2.2 + ce * 6 * max(0, 1 - ce), gold_rays,
                     ray_fade * (1.6 - 0.9 * ease_out(ce / 1.2)))
                burst(frame, W / 2, 760, ce / 0.6, gold_rays, 1100)
                burst(frame, W / 2, 760, (ce - 0.15) / 0.7, (255, 255, 255), 900)
            sw = (tt - a) / 0.55                                  # card swoops in, tilted, then settles
            if sw < 1:
                k = back_out(sw)
                rot = -28 * (1 - ease_out(sw))
                cx_ = -260 + (W / 2 + 260) * ease_out(sw)
                cy_ = 1500 - 600 * k
                cimg = card.rotate(rot, resample=Image.BICUBIC, expand=True)
                paste(frame, cimg, cx_, cy_, min(1, sw * 2) * fade, 0.55 + 0.45 * min(1, k))
            else:
                paste(frame, card, W / 2, 900, fade)
            q = back_out((tt - a - 0.45) / 0.4)
            if q > 0:
                paste(frame, ans_pill, W / 2, 520, min(1, q) * fade, max(0.01, min(1.1, q)))
            p = back_out((tt - ans_t) / 0.5)
            if tt >= ans_t:
                radial_glow(frame, W / 2, 700, 330, gold_rays, (0.55 + 0.15 * math.sin(ce * 5)) * min(1, p) * fade)
                punch = 1 + 0.35 * max(0.0, 1 - ce / 0.18) if ce < 0.18 else 1
                paste(frame, ans_layer, W / 2, 700, min(1, p) * fade, (0.6 + 0.4 * min(1.1, p)) * punch)
                if ce < 1.0:                                       # sparkle stars burst out of the answer
                    for j in range(14):
                        ang = j * (2 * math.pi / 14) + 0.2
                        dist = 120 + 520 * ease_out(ce / 0.9)
                        paste(frame, sparkle_img, W / 2 + dist * math.cos(ang), 700 + dist * 0.8 * math.sin(ang),
                              (1 - ce) * fade, 0.6 + 0.8 * (1 - ce))
                ep = back_out((tt - ans_t - 0.2) / 0.5)
                if ans_dia is not None and ep > 0:        # picture puzzles SHOW the answer
                    paste(frame, ans_dia, W / 2, 960 + 6 * math.sin((tt - ans_t) * 2), min(1, ep) * fade,
                          max(0.01, min(1.08, ep)))
                elif ans_em is not None and ep > 0:
                    bob = 10 * math.sin((tt - ans_t) * 3)
                    paste(frame, ans_em, W / 2, 935 + bob, min(1, ep) * fade, max(0.01, min(1.15, ep)))
                    for j in range(5):                          # twinkling sparkles around the answer picture
                        ang = j * 1.256 + (tt - ans_t) * 0.8
                        tw = 0.5 + 0.5 * math.sin((tt - ans_t) * 6 + j * 2)
                        paste(frame, sparkle_img, W / 2 + 190 * math.cos(ang), 935 + 150 * math.sin(ang),
                              tw * min(1, ep) * fade, 0.4 + 0.6 * tw)
            else:
                dots = "." * (1 + int((tt - a) * 3) % 3)
                paste(frame, text_layer([dots], font("Display", 120), 120, WHITE, 400), W / 2, 700,
                      min(1, max(0, q)) * fade)
            r = ease_out((tt - ans_t - 0.8) / 0.5)
            paste(frame, reason_layer, W / 2, 1250 if ans_dia is not None else 1185, r * fade)
            draw_confetti(frame, confetti_reveal, tt - ans_t)
            draw_rain(frame, rain_reveal, tt - ans_t - 0.35)
            if 0 <= tt - ans_t < 0.3:                             # flash + camera shake on the reveal
                ce = tt - ans_t
                frame.alpha_composite(Image.new("RGBA", frame.size, (255, 255, 255, int(170 * (1 - ce / 0.3)))))
                amp = 14 * (1 - ce / 0.3)
                frame = ImageChops.offset(frame, int(amp * math.sin(ce * 90)), int(amp * math.cos(ce * 75)))

        a, b = span["outro"]
        if tt >= a:
            o = tt - a
            dim = Image.new("RGBA", frame.size, (10, 12, 30, int(150 * ease_out(o / 0.3))))
            frame.alpha_composite(dim)
            rays(frame, W / 2, 620, tt, accent, ease_out(o / 0.5))
            burst(frame, W / 2, 620, o / 0.6, accent)
            draw_confetti(frame, confetti_outro, o - 0.1)
            paste(frame, did_layer, W / 2, 620, min(1, ease_out(o / 0.3)), max(0.01, back_out(o / 0.45)))
            bp = back_out((o - 0.45) / 0.4)
            pulse = 1 + 0.05 * math.sin(max(0, o - 0.9) * 2 * math.pi * 1.6) if o > 0.9 else 1
            paste(frame, follow_btn, W / 2, 1010, min(1, max(0, bp)), max(0.01, bp) * pulse)
            paste(frame, daily_layer, W / 2, 1220, ease_out((o - 0.75) / 0.35))
            cp2 = ease_out((o - 1.0) / 0.35)
            paste(frame, comment_layer, W / 2, 1420 + (1 - cp2) * 60, cp2)
            lp = back_out((o - 0.2) / 0.5)                     # brand lockup: logo, name, handle
            paste(frame, shine(brand_logo.rotate(-20 * (1 - min(1, max(0, lp))), expand=True), (o - 0.7) / 0.45),
                  W / 2 - 300, 1665, min(1, max(0, lp)), max(0.01, lp))
            np_ = ease_out((o - 0.35) / 0.35)
            paste(frame, brand_name, W / 2 + 90, 1625 + (1 - np_) * 30, np_)
            paste(frame, brand_sub, W / 2 + 90, 1690, ease_out((o - 0.5) / 0.3))
            paste(frame, handle, W / 2 + 90, 1745, ease_out((o - 0.6) / 0.3))
        if first_frame is None:
            first_frame = frame.copy()                          # the opening frame, for the seamless loop
        elif tt > total - LOOP and base is not None:           # loop: outro fades to the clean background,
            w_ = (tt - (total - LOOP)) / LOOP                   # then the opening frame fades in (no overlap)
            if w_ < 0.5:
                frame = Image.blend(frame, base, ease_out(w_ * 2))
            else:
                frame = Image.blend(base, first_frame, min(1.0, ease_out((w_ - 0.5) * 2) * 1.02))

        rgb = frame.convert("RGB")
        for name, rt in review_times.items():
            if name not in frames_for_review and tt >= rt:
                buf = io.BytesIO()
                rgb.resize((540, 960)).save(buf, "JPEG", quality=80)
                frames_for_review[name] = buf.getvalue()
        enc.stdin.write(rgb.tobytes())
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("ffmpeg video encode failed")

    # audio
    S, vg = T["sounds"], T.get("voice_gain", 1.0)
    snd = lambda k: (read_audio(SFX / S[k]["file"]), S[k]["gain"])  # noqa: E731
    ans_t = span["reveal"][0] + 0.35 + voices["reveal_intro"][1] + 0.15
    events = []
    for t0, key in ((0.0, "intro_sting"), (span["puzzle"][0] - 0.05, "puzzle_in"), (span["reveal"][0], "reveal_chime"),
                    (ans_t, "celebration"), (span["outro"][0], "outro_chime"), (span["outro"][0] + 0.45, "outro_pop")):
        clip, g = snd(key)
        events.append((t0, clip, g, False))
    for t0, key in ((span["hook"][0] + 0.15, "hook"), (span["puzzle"][0] + 0.2, "puzzle"),
                    (span["timer"][0] + 0.1, "prompt"), (span["reveal"][0] + 0.35, "reveal_intro"),
                    (ans_t, "reveal"), (span["outro"][0] + 0.3, "outro")):
        events.append((t0, read_audio(voices[key][0]), vg, True))
    for s_ in range(timer_s):
        clip, g = snd("tick" if s_ % 2 == 0 else "tock")
        events.append((span["timer"][0] + cd_delay + s_, clip, g, False))
    audio = mix(total, events)
    if timeline is not None:                      # exact scene timings, kept for the weekly compilation
        timeline.update({k: [round(a, 3), round(b, 3)] for k, (a, b) in span.items()})
        timeline.update({"total": round(total, 3), "cd_delay": round(cd_delay, 3), "ans_t": round(ans_t, 3),
                         "puzzle_voice": round(voices["puzzle"][1], 3), "template": 2})
    wav = OUT / f"{puzzle['id']}.wav"
    write_wav(wav, audio)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(silent), "-i", str(wav), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_path)], check=True)
    silent.unlink(missing_ok=True)
    wav.unlink(missing_ok=True)
    return total, [frames_for_review[k] for k in ("hook", "puzzle", "timer", "reveal", "outro") if k in frames_for_review]
