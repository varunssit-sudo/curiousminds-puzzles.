"""Flow & Formula: original background music, synthesised in code (no licensing), one cue per voiceover section with
equal-power crossfades and a soft whoosh into the big changes, ducked under the voice and loudness-normalised.

Usage: python music.py <voice.mp3> <sections.json> <out.mp3> [tail_seconds=2.5]
sections.json: [{"name": "hook", "start": 0.0, "cue": "hook"}, ...]  (start in seconds; cues below)"""
import json, subprocess, sys, tempfile, os
import numpy as np

SR = 44100
BPM = 120
BEAT = 60 / BPM
BAR = 4 * BEAT
# A minor - F - C - G (vi-IV-I-V in C): bright, modern, corporate-tech
PROG = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]
ROOTS = [45, 41, 48, 43]


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def env(n, a, r):
    e = np.ones(n)
    a, r = int(a * SR), int(r * SR)
    if a:
        e[:a] = np.linspace(0, 1, a)
    if r:
        e[-r:] *= np.linspace(1, 0, r)
    return e


def tone(f, dur, kind="sine", a=0.005, r=0.2, decay=None):
    n = int(dur * SR)
    t = np.arange(n) / SR
    if kind == "pad":
        x = sum(np.sin(2 * np.pi * f * d * t) for d in (0.997, 1.0, 1.003)) / 3
        x += 0.25 * np.sin(2 * np.pi * 2 * f * t)
    elif kind == "pluck":
        x = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2 * f * t) + 0.12 * np.sin(2 * np.pi * 3 * f * t)
    elif kind == "bell":
        x = np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * 2.76 * f * t) * np.exp(-t * 6)
    elif kind == "bass":
        x = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2 * f * t)
    else:
        x = np.sin(2 * np.pi * f * t)
    e = env(n, a, min(r, dur / 2))
    if decay:
        e *= np.exp(-t * decay)
    return x * e


def kick(soft=1.0):
    t = np.arange(int(0.35 * SR)) / SR
    f = 50 + 90 * np.exp(-t * 30)
    return soft * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)


def hat(rng, amt=1.0):
    n = int(0.06 * SR)
    x = rng.standard_normal(n)
    x = np.diff(np.concatenate([[0], x]))  # crude high-pass
    return amt * 0.25 * x * np.exp(-np.arange(n) / SR * 60)


def add(buf, x, at):
    i = int(at * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(x))
    buf[i:j] += x[: j - i]


def cue(kind, total, rng):
    """Render one cue across the whole timeline (it is faded in/out later)."""
    b = np.zeros(int(total * SR))
    bars = int(total / BAR) + 1
    for k in range(bars):
        t0 = k * BAR
        ch, root = PROG[k % 4], ROOTS[k % 4]
        if kind in ("calm", "demo", "pad", "cta", "benefits"):
            for m in ch:
                add(b, 0.10 * tone(hz(m), BAR + 0.3, "pad", a=0.4, r=0.6), t0)
        if kind == "hook":  # energetic 16th-note arpeggio + four-on-the-floor
            notes = ch + [ch[0] + 12]
            for s in range(16):
                add(b, 0.16 * tone(hz(notes[s % 4] + 12), 0.18, "pluck", r=0.12, decay=14), t0 + s * BEAT / 4)
            for q in range(4):
                add(b, 0.55 * kick(), t0 + q * BEAT)
                add(b, hat(rng, 0.9), t0 + q * BEAT + BEAT / 2)
            add(b, 0.22 * tone(hz(root), BAR, "bass", r=0.1), t0)
        if kind == "calm":  # setup: airy pad + slow 8th plucks
            for s in range(8):
                add(b, 0.07 * tone(hz(ch[s % 3] + 12), 0.4, "pluck", r=0.3, decay=6), t0 + s * BEAT / 2)
        if kind == "demo":  # steady, focused: soft pulse so the steps feel paced
            for s in range(8):
                add(b, 0.08 * tone(hz(ch[(s * 2) % 3] + 12), 0.3, "pluck", r=0.2, decay=8), t0 + s * BEAT / 2)
            add(b, 0.30 * kick(), t0)
            add(b, 0.30 * kick(), t0 + 2 * BEAT)
            for q in range(4):
                add(b, hat(rng, 0.35), t0 + q * BEAT + BEAT / 2)
            add(b, 0.14 * tone(hz(root), BAR, "bass", a=0.05, r=0.3), t0)
        if kind == "benefits":  # confident and faster: 16th arps, driving bass, hats
            notes = ch + [ch[1] + 12]
            for s in range(16):
                add(b, 0.12 * tone(hz(notes[(s * 3) % 4] + 12), 0.16, "pluck", r=0.1, decay=16), t0 + s * BEAT / 4)
            for q in range(4):
                add(b, 0.50 * kick(), t0 + q * BEAT)
                add(b, hat(rng, 0.8), t0 + q * BEAT + BEAT / 2)
                add(b, hat(rng, 0.4), t0 + q * BEAT + 3 * BEAT / 4)
            for e in range(8):
                add(b, 0.18 * tone(hz(root), BEAT / 2, "bass", r=0.05), t0 + e * BEAT / 2)
        if kind == "pad":  # informative: pad only, a breath before the close
            add(b, 0.05 * tone(hz(ch[2] + 12), BAR, "bell", r=0.5, decay=2), t0)
        if kind == "cta":  # warm and enthusiastic: bell melody over pad, gentle kick
            mel = [ch[2] + 12, ch[1] + 12, ch[0] + 12, ch[1] + 12]
            for s in range(4):
                add(b, 0.10 * tone(hz(mel[s]), BEAT * 0.9, "bell", r=0.4, decay=3), t0 + s * BEAT)
            add(b, 0.40 * kick(), t0)
            add(b, 0.30 * kick(), t0 + 2 * BEAT)
            add(b, 0.16 * tone(hz(root), BAR, "bass", a=0.05, r=0.3), t0)
    return b


def whoosh(rng, dur=1.2):
    n = int(dur * SR)
    x = np.convolve(rng.standard_normal(n), np.ones(30) / 30, "same")
    return 0.35 * x * np.linspace(0, 1, n) ** 2 * env(n, 0, 0.15)


def reverb(x, rng, secs=1.6, mix=0.22):
    n = int(secs * SR)
    ir = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 4)
    wet = np.fft.irfft(np.fft.rfft(x, len(x) + n) * np.fft.rfft(ir, len(x) + n))[: len(x)]
    wet /= np.max(np.abs(wet)) + 1e-9
    return (1 - mix) * x + mix * wet * np.max(np.abs(x))


def main(voice, sections_path, out, tail="2.5"):
    tail = float(tail)
    secs = json.load(open(sections_path))
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", voice],
                               capture_output=True, text=True, check=True).stdout)
    total = dur + tail  # let the last chord ring out after the voice
    rng = np.random.default_rng(7)
    mix = np.zeros(int(total * SR))
    xf = 0.9  # crossfade seconds
    for i, s in enumerate(secs):
        start = max(0.0, s["start"] - xf / 2)
        end = secs[i + 1]["start"] - xf / 2 if i + 1 < len(secs) else total
        c = cue(s["cue"], total, rng)
        g = np.zeros(len(mix))
        a, b2 = int(start * SR), int(min(total, end + xf) * SR)
        g[a:b2] = 1.0
        if i > 0:  # equal-power fade in
            n = int(xf * SR)
            g[a:a + n] = np.sin(np.linspace(0, np.pi / 2, n))
        if i + 1 < len(secs):
            n = int(xf * SR)
            g[b2 - n:b2] = np.cos(np.linspace(0, np.pi / 2, n))
        else:
            n = int(max(0.3, tail) * SR)
            g[-n:] *= np.linspace(1, 0, n) ** 1.5
        mix += c * g
        if i > 0 and s.get("whoosh"):
            add(mix, whoosh(rng), s["start"] - 1.2)
    mix = reverb(mix, rng)
    mix /= np.max(np.abs(mix)) + 1e-9
    stereo = np.stack([mix, np.roll(mix, int(0.012 * SR))], 1)  # a little width
    tmp = tempfile.mkdtemp()
    raw = os.path.join(tmp, "music.f32")
    (0.8 * stereo).astype(np.float32).tofile(raw)
    # music ducks under the voice (sidechain), then the mix is normalised to -14 LUFS for Reels/Shorts
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", raw, "-i", voice,
                    "-filter_complex",
                    f"[1:a]aformat=channel_layouts=stereo,aresample=44100,apad=whole_dur={total:.2f},asplit=2[v][sc];"
                    "[0:a]volume=0.1078[m];"
                    "[m][sc]sidechaincompress=threshold=0.012:ratio=10:attack=10:release=400:makeup=1[md];"
                    "[v][md]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11",
                    "-ar", "44100", "-b:a", "192k", out], check=True)
    music_only = out[:-4] + " music only.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", raw,
                    "-af", "loudnorm=I=-20:TP=-2", "-b:a", "192k", music_only], check=True)
    print(out, music_only)


if __name__ == "__main__":
    main(*sys.argv[1:5])
