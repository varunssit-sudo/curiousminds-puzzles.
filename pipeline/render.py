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
from PIL import Image, ImageDraw, ImageFilter

from common import FPS, H, OUT, SFX, TEMPLATES, W, font, hex_rgb
from visuals import emoji_png, inline_emoji, pick_emojis, sequence, strip_sequence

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


def make_confetti(seed, n=90, origin=(540, 760)):
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        ang = rng.uniform(-math.pi, 0)          # upward fan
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


def mix(total, events, bed_gain=0.10):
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
def render(puzzle, level_cfg, level_no, voices, out_path, emojis=None):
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

    beat("intro", 1.5)
    beat("hook", voices["hook"][1] + 0.35)
    beat("puzzle", voices["puzzle"][1] + 0.5)
    beat("timer", max(timer_s, voices["prompt"][1] + 0.6) + 0.3)
    beat("reveal", voices["reveal_intro"][1] + 0.5 + voices["reveal"][1] + 0.9)
    beat("outro", max(3.0, voices["outro"][1] + 1.0))
    total = t
    span = {n: (a, b) for n, a, b in beats}

    # static layers
    title = text_layer(["CURIOUS MINDS", "PUZZLES"], font("Bold", 64), 64, WHITE, 900, 1.15)
    hook_f, hook_lines, hook_size = fit_text(level_cfg["hook"].replace("...", "…"), "Display", 880, 420, 130, 80)
    hook_layer = text_layer(hook_lines, hook_f, hook_size, accent, 960)
    seq = sequence(puzzle["puzzle"])
    emojis = [] if seq else (emojis if emojis is not None else pick_emojis(puzzle))
    em_imgs = [im for im in (emoji_png(e, 190) for e in emojis) if im is not None][:3]
    has_art = bool(seq or em_imgs)
    text_h = 470 if has_art else 760
    ptext = strip_sequence(puzzle["puzzle"]) if seq else puzzle["puzzle"]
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
    af, alines, asize = fit_text(puzzle["answer"], "Display", 840, 300, 130, 60, 1.15)
    ans_layer = text_layer(alines, af, asize, WHITE, 900, 1.2)
    rf, rlines, rsize = fit_text(puzzle["reason"], "Round", 820, 420, 50, 34, 1.35)
    reason_layer = text_layer(rlines, rf, rsize, SOFT, 900, 1.35)
    handle = text_layer(["@CuriousMindsPuzzle"], font("Medium", 34), 34, (170, 180, 220), 700)
    small_logo = logo.resize((92, 92), Image.LANCZOS)
    big_logo = logo.resize((440, 440), Image.LANCZOS)
    title_letters = []
    tf = font("Display", 96)
    for word_i, word in enumerate(["CURIOUS", "MINDS"]):
        wx = W / 2 - tf.getlength(word) / 2
        for ch in word:
            lw = tf.getlength(ch)
            title_letters.append((ch, wx + lw / 2, 1150 + word_i * 104))
            wx += lw
    letter_cache = {}
    sub_layer = text_layer(["P U Z Z L E S"], font("Medium", 40), 40, accent, 900)
    chip = pill(f"LEVEL {level_no}  ·  {level_cfg['name'].upper()}", font("Bold", 38), accent, (20, 24, 48))
    did_layer = text_layer(["Did you", "get it?"], font("Display", 150), 150, WHITE, 1000, 1.0)
    follow_btn = pill("+  FOLLOW", font("Display", 76), accent, (20, 24, 48), (70, 28))
    daily_layer = text_layer(["A new puzzle every day", "7 PM Dubai"], font("Medium", 46), 46, SOFT, 1000, 1.3)
    comment_layer = pill("Comment your answer below", font("Medium", 38), (255, 255, 255), (30, 34, 70), (40, 18))
    seed = sum(ord(c) for c in puzzle["id"])
    confetti_reveal = make_confetti(seed, 80, (540, 760))
    confetti_outro = make_confetti(seed + 7, 120, (540, 1000))

    card_cy = 860
    frames_for_review = {}
    review_times = {"hook": (span["hook"][0] + span["hook"][1]) / 2, "puzzle": span["puzzle"][1] - 0.2,
                    "timer": (span["timer"][0] + span["timer"][1]) / 2, "reveal": span["reveal"][1] - 0.3,
                    "outro": span["outro"][1] - 0.3}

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

        a, b = span["intro"]
        if tt < b + 0.25:
            out_fade = 1 - ease_out((tt - (b - 0.1)) / 0.3)
            punch = 1 + 0.12 * ease_out((tt - (b - 0.15)) / 0.3)      # zoom-punch into the hook
            rays(frame, W / 2, 800, tt, accent, ease_out(tt / 0.4) * out_fade)
            burst(frame, W / 2, 800, tt / 0.55, accent)
            burst(frame, W / 2, 800, (tt - 0.18) / 0.6, (255, 255, 255), 700)
            p = back_out(tt / 0.5)
            rot = -30 * (1 - ease_out(tt / 0.5))
            lg = big_logo.rotate(rot, resample=Image.BICUBIC, expand=True)
            lg = shine(lg, (tt - 0.55) / 0.45)
            paste(frame, lg, W / 2, 800, out_fade, max(0.01, p) * punch)
            for k, (ch, lx, ly) in enumerate(title_letters):
                lp = back_out((tt - 0.3 - k * 0.035) / 0.35)
                if lp <= 0:
                    continue
                if ch not in letter_cache:
                    letter_cache[ch] = text_layer([ch], tf, 96, WHITE, 140, 1.0)
                paste(frame, letter_cache[ch], W / 2 + (lx - W / 2) * punch, ly - 70 * (1 - min(1, lp)),
                      min(1, max(0, lp)) * out_fade, 0.6 + 0.4 * min(1, lp))
            paste(frame, sub_layer, W / 2, 1370, ease_out((tt - 0.75) / 0.3) * out_fade)
            cp = ease_out((tt - 0.85) / 0.35)
            paste(frame, chip, W / 2 + (1 - cp) * -700, 1490, cp * out_fade)
            if b - 0.12 <= tt < b + 0.1:                        # white flash cut
                fl = Image.new("RGBA", frame.size, (255, 255, 255, int(120 * (1 - abs(tt - (b - 0.01)) / 0.12))))
                frame.alpha_composite(fl)

        if tt >= span["hook"][0] and tt < span["outro"][0]:
            bp = ease_out((tt - span["hook"][0]) / 0.45)
            paste(frame, badge, W / 2, 150 + (1 - bp) * -120, bp)

        a, b = span["hook"]
        if a <= tt < b + 0.3:
            p = ease_out((tt - a) / 0.4)
            fade = 1 - ease_out((tt - b + 0.1) / 0.35)
            paste(frame, hook_layer, W / 2, 900 + (1 - p) * 80, p * fade)

        a, _ = span["puzzle"]
        _, rend = span["timer"]
        if a <= tt < rend + 0.25:
            p = ease_out((tt - a) / 0.45)
            fade = 1 - ease_out((tt - rend) / 0.25)
            in_timer = tt >= span["timer"][0]
            lift = 220 * ease_out((tt - span["timer"][0]) / 0.5) if in_timer else 0
            cy = card_cy - lift
            paste(frame, card, W / 2, cy, p * fade, 0.94 + 0.06 * p)
            art_y = cy - 330
            text_cy = cy + (-120 if seq else (110 if has_art else 0))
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
            paste(frame, prompt_layer, W / 2, 1230, min(1, max(0, pp)) * fade, max(0.01, pp))
            ring, shake = countdown(tt, a, timer_s, accent)
            paste(frame, ring, W / 2 + shake, 1610, p * fade, 1.0 * (0.6 + 0.4 * back_out((tt - a) / 0.5)))

        a, b = span["reveal"]
        if a <= tt < b + 0.3:
            ans_t = a + 0.35 + voices["reveal_intro"][1] + 0.15
            c = ease_out((tt - a) / 0.4)
            q = ease_out((tt - a - 0.1) / 0.4)
            p = back_out((tt - ans_t) / 0.5)
            r = ease_out((tt - ans_t - 0.8) / 0.5)
            fade = 1 - ease_out((tt - b) / 0.3)
            paste(frame, card, W / 2, 900, c * fade)
            paste(frame, ans_label, W / 2, 560, q * fade)
            if tt >= ans_t:
                paste(frame, ans_layer, W / 2, 760, min(1, p) * fade, 0.7 + 0.3 * min(1, p))
            else:
                dots = "." * (1 + int((tt - a) * 3) % 3)
                paste(frame, text_layer([dots], font("Bold", 110), 110, WHITE, 400), W / 2, 760, q * fade)
            paste(frame, reason_layer, W / 2, 1080, r * fade)
            draw_confetti(frame, confetti_reveal, tt - ans_t)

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
            lp = back_out((o - 0.2) / 0.5)
            paste(frame, logo.resize((150, 150), Image.LANCZOS).rotate(-20 * (1 - min(1, max(0, lp))), expand=True),
                  W / 2 - 170, 1660, min(1, max(0, lp)), max(0.01, lp))
            paste(frame, handle, W / 2 + 90, 1660, ease_out((o - 0.4) / 0.3))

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
    events = [(0.0, read_audio(SFX / "sparkle.wav"), 0.55, False),
              (0.12, read_audio(SFX / "pop.wav"), 0.8, False),
              (span["outro"][0], read_audio(SFX / "chime.wav"), 0.45, False),
              (span["outro"][0] + 0.45, read_audio(SFX / "pop.wav"), 0.6, False),
              (span["hook"][0] - 0.05, read_audio(SFX / "blip.wav"), 0.45, False),
              (span["hook"][0] + 0.15, read_audio(voices["hook"][0]), 1.0, True),
              (span["puzzle"][0] - 0.05, read_audio(SFX / "blip.wav"), 0.35, False),
              (span["puzzle"][0] + 0.2, read_audio(voices["puzzle"][0]), 1.0, True),
              (span["timer"][0] + 0.1, read_audio(voices["prompt"][0]), 1.0, True),
              (span["reveal"][0], read_audio(SFX / "chime.wav"), 0.6, False),
              (span["reveal"][0] + 0.35, read_audio(voices["reveal_intro"][0]), 1.0, True),
              (span["reveal"][0] + 0.35 + voices["reveal_intro"][1] + 0.15, read_audio(voices["reveal"][0]), 1.0, True),
              (span["outro"][0] + 0.3, read_audio(voices["outro"][0]), 1.0, True),
              (span["reveal"][0] + 0.35 + voices["reveal_intro"][1] + 0.15, read_audio(SFX / "pop.wav"), 0.55, False)]
    tick = read_audio(SFX / "tick.wav")
    for s in range(timer_s):
        events.append((span["timer"][0] + s, tick, 0.45, False))
    audio = mix(total, events)
    wav = OUT / f"{puzzle['id']}.wav"
    write_wav(wav, audio)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(silent), "-i", str(wav), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out_path)], check=True)
    silent.unlink(missing_ok=True)
    wav.unlink(missing_ok=True)
    return total, [frames_for_review[k] for k in ("hook", "puzzle", "timer", "reveal", "outro") if k in frames_for_review]
