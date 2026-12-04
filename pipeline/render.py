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
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw

from common import FPS, H, OUT, SFX, TEMPLATES, W, font, hex_rgb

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
def render(puzzle, level_cfg, level_no, voices, out_path):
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
    hook_f, hook_lines, hook_size = fit_text(level_cfg["hook"].replace("...", "…"), "Bold", 880, 420, 92, 60)
    hook_layer = text_layer(hook_lines, hook_f, hook_size, accent, 960)
    pf, plines, psize = fit_text(puzzle["puzzle"], "Bold", 840, 720, 66, 38)
    puzzle_layer = text_layer(plines, pf, psize, WHITE, 900)
    prompt_layer = text_layer(["Pause & comment", "your answer \U0001F447" if False else "your answer"],
                              font("Medium", 52), 52, SOFT, 900, 1.2)
    ans_label = text_layer(["ANSWER"], font("Bold", 48), 48, accent, 600)
    af, alines, asize = fit_text(puzzle["answer"], "Bold", 840, 300, 96, 52, 1.2)
    ans_layer = text_layer(alines, af, asize, WHITE, 900, 1.2)
    rf, rlines, rsize = fit_text(puzzle["reason"], "Medium", 820, 420, 46, 32, 1.35)
    reason_layer = text_layer(rlines, rf, rsize, SOFT, 900, 1.35)
    handle = text_layer(["@CuriousMindsPuzzle"], font("Medium", 34), 34, (170, 180, 220), 700)
    small_logo = logo.resize((92, 92), Image.LANCZOS)
    big_logo = logo.resize((440, 440), Image.LANCZOS)
    title_letters = []
    tf = font("Bold", 76)
    for word_i, word in enumerate(["CURIOUS", "MINDS"]):
        wx = W / 2 - tf.getlength(word) / 2
        for ch in word:
            lw = tf.getlength(ch)
            title_letters.append((ch, wx + lw / 2, 1150 + word_i * 92))
            wx += lw
    letter_cache = {}
    sub_layer = text_layer(["P U Z Z L E S"], font("Medium", 40), 40, accent, 900)
    chip = pill(f"LEVEL {level_no}  ·  {level_cfg['name'].upper()}", font("Bold", 38), accent, (20, 24, 48))
    did_layer = text_layer(["Did you", "get it?"], font("Bold", 120), 120, WHITE, 1000, 1.05)
    follow_btn = pill("+  FOLLOW", font("Bold", 64), accent, (20, 24, 48), (70, 30))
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
                    letter_cache[ch] = text_layer([ch], tf, 76, WHITE, 120, 1.0)
                paste(frame, letter_cache[ch], W / 2 + (lx - W / 2) * punch, ly - 70 * (1 - min(1, lp)),
                      min(1, max(0, lp)) * out_fade, 0.6 + 0.4 * min(1, lp))
            paste(frame, sub_layer, W / 2, 1345, ease_out((tt - 0.75) / 0.3) * out_fade)
            cp = ease_out((tt - 0.85) / 0.35)
            paste(frame, chip, W / 2 + (1 - cp) * -700, 1470, cp * out_fade)
            if b - 0.12 <= tt < b + 0.1:                        # white flash cut
                fl = Image.new("RGBA", frame.size, (255, 255, 255, int(120 * (1 - abs(tt - (b - 0.01)) / 0.12))))
                frame.alpha_composite(fl)

        if tt >= span["hook"][0] and tt < span["outro"][0]:
            bp = ease_out((tt - span["hook"][0]) / 0.45)
            paste(frame, badge, W / 2, 150 + (1 - bp) * -120, bp)
            frame.alpha_composite(small_logo, (60, H - 150))
            paste(frame, handle, W / 2 + 40, H - 104, 0.9)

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
            cy = card_cy - (220 * ease_out((tt - span["timer"][0]) / 0.5) if in_timer else 0)
            paste(frame, card, W / 2, cy, p * fade, 0.94 + 0.06 * p)
            paste(frame, puzzle_layer, W / 2, cy, p * fade)

        a, b = span["timer"]
        if a <= tt < b + 0.2:
            p = ease_out((tt - a) / 0.4)
            fade = 1 - ease_out((tt - b) / 0.2)
            paste(frame, prompt_layer, W / 2, 1240, p * fade)
            remaining = max(0.0, (a + timer_s) - tt)
            frac = remaining / timer_s
            ring = Image.new("RGBA", (420, 420), (0, 0, 0, 0))
            d = ImageDraw.Draw(ring)
            d.ellipse((20, 20, 400, 400), outline=(255, 255, 255, 40), width=22)
            if frac > 0:
                d.arc((20, 20, 400, 400), -90, -90 + 360 * frac, fill=(*accent, 255), width=22)
            num = int(math.ceil(remaining)) if remaining > 0 else 0
            pulse = 1 + 0.08 * max(0, 1 - ((a + timer_s - tt) % 1) * 4) if remaining > 0 else 1
            d.text((210, 210), str(num) if remaining > 0 else "?", font=font("Bold", int(150 * pulse)),
                   fill=WHITE, anchor="mm")
            paste(frame, ring, W / 2, 1560, p * fade)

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
    events = [(0.0, read_audio(SFX / "whoosh.wav"), 0.6, False),
              (0.12, read_audio(SFX / "pop.wav"), 0.8, False),
              (span["outro"][0], read_audio(SFX / "chime.wav"), 0.45, False),
              (span["outro"][0] + 0.45, read_audio(SFX / "pop.wav"), 0.6, False),
              (span["hook"][0] - 0.2, read_audio(SFX / "whoosh.wav"), 0.5, False),
              (span["hook"][0] + 0.15, read_audio(voices["hook"][0]), 1.0, True),
              (span["puzzle"][0] - 0.15, read_audio(SFX / "whoosh.wav"), 0.4, False),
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
