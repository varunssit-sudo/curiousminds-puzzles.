"""Builds the reusable asset templates used in every video.

Outputs (assets/templates, assets/sfx):
  background.png        1080x1920 navy gradient with a faint jigsaw pattern (taller, for slow drift)
  logo.png              circular channel logo, 512px
  badge_1/2/3.png       level badges (teal / amber / violet)
  card.png              rounded translucent puzzle card
  end_card.png          outro: logo, "Follow for tomorrow's puzzle", handle
  sfx/tick.wav          countdown tick
  sfx/chime.wav         reveal chime
  sfx/sparkle.wav       intro sting: rising mallet arpeggio with shimmer
  sfx/tick.wav, tock.wav  countdown tick-tock with echo
  sfx/blip.wav          scene change: playful two-note bloop
  sfx/pop.wav           intro pop
  sfx/bed.wav           60 s soft music bed (loops under the voice)
Run: python pipeline/make_assets.py
"""
import math
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from common import ASSETS, SFX, TEMPLATES, W, H, config, font, hex_rgb

NAVY = (15, 27, 69)


def jigsaw_paths(w, h, cell):
    """Return list of polylines for jigsaw cut lines (approximated with points)."""
    lines = []

    def edge(p, q, sign, steps=24):
        (x0, y0), (x1, y1) = p, q
        L = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        nx, ny = -uy * sign, ux * sign
        pts = [p, (x0 + ux * 0.38 * L, y0 + uy * 0.38 * L)]
        cx, cy, r = x0 + ux * 0.5 * L + nx * 0.12 * L, y0 + uy * 0.5 * L + ny * 0.12 * L, 0.15 * L
        start = math.atan2(-(ny), -(nx))
        for i in range(steps + 1):
            a = start - math.pi * 0.85 + (2 * math.pi * 0.85) * i / steps
            pts.append((cx + r * math.cos(a) * (1 if sign > 0 else 1), cy + r * math.sin(a)))
        pts += [(x0 + ux * 0.62 * L, y0 + uy * 0.62 * L), q]
        return pts

    xs = list(range(0, w + cell, cell))
    ys = list(range(0, h + cell, cell))
    for k, y in enumerate(ys[1:-1], 1):
        pts = []
        for i in range(len(xs) - 1):
            pts += edge((xs[i], y), (xs[i + 1], y), 1 if (i + k) % 2 else -1)
        lines.append(pts)
    for j, x in enumerate(xs[1:-1], 1):
        pts = []
        for i in range(len(ys) - 1):
            pts += edge((x, ys[i]), (x, ys[i + 1]), 1 if (i + j) % 2 else -1)
        lines.append(pts)
    return lines


def background():
    bw, bh = W + 120, H + 240  # oversized for slow drift
    yy, xx = np.mgrid[0:bh, 0:bw]
    d = np.sqrt(((xx - bw / 2) / bw) ** 2 + ((yy - bh * 0.4) / bh) ** 2) * 1.6
    d = np.clip(d, 0, 1)[..., None]
    c0, c1 = np.array([27, 42, 92]), np.array([10, 17, 41])
    img = Image.fromarray((c0 * (1 - d) + c1 * d).astype(np.uint8), "RGB")
    over = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    dr = ImageDraw.Draw(over)
    for pts in jigsaw_paths(bw, bh, 180):
        dr.line(pts, fill=(120, 140, 220, 26), width=4, joint="curve")
    img = Image.alpha_composite(img.convert("RGBA"), over)
    img.save(TEMPLATES / "background.png")


def logo():
    src = Image.open(ASSETS / "brand" / "profile.png").convert("RGBA").resize((512, 512), Image.LANCZOS)
    mask = Image.new("L", (512, 512), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, 511, 511), fill=255)
    src.putalpha(mask)
    src.save(TEMPLATES / "logo.png")


def badges(cfg):
    for lvl, info in cfg["levels"].items():
        col = hex_rgb(info["accent"])
        text = f"LEVEL {lvl} · {info['name'].upper()}"
        f = font("Bold", 38)
        tw = int(f.getlength(text))
        bw, bh = tw + 110, 84
        im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((2, 2, bw - 3, bh - 3), radius=42, fill=(*NAVY, 230), outline=col, width=5)
        d.ellipse((30, bh // 2 - 11, 52, bh // 2 + 11), fill=col)
        d.text((68, bh // 2), text, font=f, fill=col, anchor="lm")
        im.save(TEMPLATES / f"badge_{lvl}.png")


def card():
    cw, ch = 960, 900
    im = Image.new("RGBA", (cw + 60, ch + 60), (0, 0, 0, 0))
    shadow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((30, 40, cw + 30, ch + 40), 48, fill=(0, 0, 0, 110))
    im = Image.alpha_composite(im, shadow.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((30, 30, cw + 30, ch + 30), 48, fill=(255, 255, 255, 22), outline=(255, 255, 255, 60), width=3)
    im.save(TEMPLATES / "card.png")


def end_card(cfg):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lg = Image.open(TEMPLATES / "logo.png").resize((420, 420), Image.LANCZOS)
    im.alpha_composite(lg, ((W - 420) // 2, 560))
    d = ImageDraw.Draw(im)
    d.text((W // 2, 1080), "Follow for", font=font("Medium", 64), fill=(220, 228, 255), anchor="mm")
    d.text((W // 2, 1170), "tomorrow's puzzle", font=font("Bold", 84), fill=(255, 255, 255), anchor="mm")
    d.text((W // 2, 1290), "Curious Minds Puzzles", font=font("Medium", 46), fill=hex_rgb(cfg["brand"]["amber"]), anchor="mm")
    im.save(TEMPLATES / "end_card.png")


# ---------- sound ----------
SR = 48000


def write_wav(path, x):
    x = np.clip(x, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


def sfx():
    t = np.arange(int(SR * 0.09)) / SR
    def clock(f):                                  # woody click + two soft echoes (120 ms, 240 ms)
        tt = np.arange(int(SR * 0.6)) / SR
        hit = (np.sin(2 * np.pi * f * tt) + 0.5 * np.sin(2 * np.pi * f * 2.3 * tt)) * np.exp(-tt * 55)
        hit += 0.25 * np.random.default_rng(int(f)).standard_normal(len(tt)) * np.exp(-tt * 300)
        out = hit.copy()
        for delay, gain in ((0.12, 0.45), (0.24, 0.22)):
            d = int(SR * delay)
            out[d:] += hit[: len(out) - d] * gain
        return out / np.max(np.abs(out)) * 0.9
    write_wav(SFX / "tick.wav", clock(1600))
    write_wav(SFX / "tock.wav", clock(1050))
    t = np.arange(int(SR * 1.6)) / SR
    chime = sum(a * np.sin(2 * np.pi * f * t) for f, a in ((880, .35), (1318.5, .25), (1760, .15)))
    chime += 0.25 * np.sin(2 * np.pi * 1108.7 * t) * (t > 0.12)
    write_wav(SFX / "chime.wav", chime * np.exp(-t * 3.2) * 0.8)
    def mallet(f, dur=0.5, decay=9.0):
        tt = np.arange(int(SR * dur)) / SR
        tone = (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(2 * np.pi * f * 4 * tt) * np.exp(-tt * 40)
                + 0.15 * np.sin(2 * np.pi * f * 2.76 * tt) * np.exp(-tt * 25))
        attack = np.minimum(1, tt / 0.003)
        return tone * attack * np.exp(-tt * decay)

    # intro sparkle: C6 E6 G6 C7 E7, 55 ms apart, plus a soft shimmer tail
    out = np.zeros(int(SR * 1.0))
    for k, f in enumerate((1046.5, 1318.5, 1568.0, 2093.0, 2637.0)):
        n = mallet(f, 0.6, 7.0) * (0.5 + 0.1 * k)
        st = int(SR * 0.055 * k)
        out[st:st + len(n)] += n[: len(out) - st]
    tt = np.arange(len(out)) / SR
    shimmer = sum(np.sin(2 * np.pi * f * tt) for f in (3136.0, 3520.0, 4186.0)) * 0.04
    out += shimmer * np.minimum(1, tt / 0.2) * np.exp(-tt * 4)
    write_wav(SFX / "sparkle.wav", out / np.max(np.abs(out)) * 0.8)
    # celebration "ta-da": quick pickup C5-E5 then a bright held C major chord with sparkle and a cymbal-ish shimmer
    def brass(f, dur, decay=2.2):
        tt = np.arange(int(SR * dur)) / SR
        tone = sum(np.sin(2 * np.pi * f * h * tt) / h ** 1.2 for h in range(1, 7))
        vib = 1 + 0.004 * np.sin(2 * np.pi * 5.5 * tt)
        tone = sum(np.sin(2 * np.pi * f * h * tt * vib) / h ** 1.2 for h in range(1, 7))
        return tone * np.minimum(1, tt / 0.015) * np.exp(-tt * decay)
    tada = np.zeros(int(SR * 1.8))
    for st, f, dur in ((0.0, 523.25, 0.12), (0.09, 659.25, 0.12)):
        n = brass(f, dur, 10) * 0.5
        i = int(SR * st)
        tada[i:i + len(n)] += n
    i = int(SR * 0.2)
    for f in (523.25, 659.25, 783.99, 1046.5):
        n = brass(f, 1.6, 2.0) * 0.32
        tada[i:i + len(n)] += n[: len(tada) - i]
    tt = np.arange(len(tada)) / SR
    noise = np.random.default_rng(5).standard_normal(len(tada))
    hiss = np.diff(np.concatenate([[0], noise])) * 0.08 * np.exp(-np.maximum(0, tt - 0.2) * 3) * (tt > 0.2)
    tada += hiss
    for k, f in enumerate((2093.0, 2637.0, 3136.0, 4186.0)):
        n = mallet(f, 0.5, 9) * 0.25
        j = int(SR * (0.25 + 0.06 * k))
        tada[j:j + len(n)] += n[: len(tada) - j]
    write_wav(SFX / "tada.wav", tada / np.max(np.abs(tada)) * 0.85)
    # scene change: G5 -> D6 bloop with a tiny pitch bend up
    tt = np.arange(int(SR * 0.32)) / SR
    a = mallet(784.0, 0.32, 14.0)
    bend = np.sin(2 * np.pi * (1174.7 * tt + 120 * tt ** 2)) * np.exp(-tt * 12) * np.minimum(1, tt / 0.003)
    b = np.zeros_like(a)
    st = int(SR * 0.07)
    b[st:] = bend[: len(b) - st]
    blip = a * 0.6 + b * 0.7
    write_wav(SFX / "blip.wav", blip / np.max(np.abs(blip)) * 0.7)
    t = np.arange(int(SR * 0.18)) / SR
    write_wav(SFX / "pop.wav", 0.6 * np.sin(2 * np.pi * (300 + 900 * t / t[-1]) * t) * np.exp(-t * 25))
    # music bed: soft pad chord progression, 60 s, gentle pulse
    t = np.arange(int(SR * 60)) / SR
    chords = [(220.0, 261.6, 329.6), (196.0, 246.9, 293.7), (174.6, 220.0, 261.6), (196.0, 246.9, 329.6)]
    bed = np.zeros_like(t)
    seg = len(t) // 16
    for i in range(16):
        s = slice(i * seg, (i + 1) * seg)
        tt = t[s] - t[s][0]
        env = np.minimum(1, tt / 0.6) * np.minimum(1, (tt[-1] - tt) / 0.6)
        for f in chords[i % 4]:
            bed[s] += np.sin(2 * np.pi * f * tt) * env * 0.12 + np.sin(2 * np.pi * f * 2 * tt) * env * 0.03
    pulse = 0.85 + 0.15 * np.sin(2 * np.pi * 2 * t)
    write_wav(SFX / "bed.wav", bed * pulse * 0.6)


def main():
    TEMPLATES.mkdir(parents=True, exist_ok=True)
    SFX.mkdir(parents=True, exist_ok=True)
    cfg = config()
    # background.png is drawn from background.svg (rsvg-convert); see assets/templates/background.svg
    logo()
    badges(cfg)
    card()
    end_card(cfg)
    sfx()
    print("Assets written to", TEMPLATES, "and", SFX)


if __name__ == "__main__":
    main()
