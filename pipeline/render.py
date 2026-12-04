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

    beat("intro", 1.2)
    beat("hook", voices["hook"][1] + 0.35)
    beat("puzzle", voices["puzzle"][1] + 0.5)
    beat("timer", max(timer_s, voices["prompt"][1] + 0.6) + 0.3)
    beat("reveal", voices["reveal_intro"][1] + 0.5 + voices["reveal"][1] + 0.9)
    beat("outro", max(2.4, voices["outro"][1] + 0.9))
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
        if tt < b + 0.3:
            p = (tt - a) / 0.45
            out_fade = 1 - ease_out((tt - (b - 0.15)) / 0.4)
            paste(frame, logo.resize((420, 420), Image.LANCZOS), W / 2, 820, out_fade, 0.2 + 0.8 * back_out(p))
            paste(frame, title, W / 2, 1200, ease_out((tt - 0.35) / 0.4) * out_fade)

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

        a, b = span["outro"]
        if tt >= a:
            p = ease_out((tt - a) / 0.5)
            paste(frame, end_card, W / 2, H / 2, p, 0.96 + 0.04 * p)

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
    events = [(0.0, read_audio(SFX / "pop.wav"), 0.7, False),
              (span["hook"][0] - 0.2, read_audio(SFX / "whoosh.wav"), 0.5, False),
              (span["hook"][0] + 0.15, read_audio(voices["hook"][0]), 1.0, True),
              (span["puzzle"][0] - 0.15, read_audio(SFX / "whoosh.wav"), 0.4, False),
              (span["puzzle"][0] + 0.2, read_audio(voices["puzzle"][0]), 1.0, True),
              (span["timer"][0] + 0.1, read_audio(voices["prompt"][0]), 1.0, True),
              (span["reveal"][0], read_audio(SFX / "chime.wav"), 0.6, False),
              (span["reveal"][0] + 0.35, read_audio(voices["reveal_intro"][0]), 1.0, True),
              (span["reveal"][0] + 0.35 + voices["reveal_intro"][1] + 0.15, read_audio(voices["reveal"][0]), 1.0, True),
              (span["outro"][0] + 0.3, read_audio(voices["outro"][0]), 1.0, True)]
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
