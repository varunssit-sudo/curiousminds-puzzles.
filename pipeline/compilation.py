"""Weekly long-form compilation: every reel that went up on YouTube in the week, re-laid out for a
16:9 landscape video (1920x1080), not the vertical reel stretched or boxed.

Layout per puzzle (same timing and sound as its reel, so no new voice is bought):
  top bar        logo + CURIOUS MINDS PUZZLES on the left, "PUZZLE 3 / 21" and the level chip on the right
  hook           the reel's hook line and teaser title, centred, with rays
  puzzle         LEFT card: pictures / diagram / picture-equation rows and the question word by word
                 RIGHT: level badge and "Can you solve it?", then PAUSE & COMMENT + the brain countdown
  reveal         LEFT keeps the question; RIGHT: ANSWER badge, the answer, its picture or diagram, the reason
Between puzzles a short "PUZZLE n" card; an opening title card and a closing card ("How many did you get?
Comment your score", FOLLOW, brand). The reel's own outro is left out, so "follow" isn't heard 21 times.

The sound of each puzzle is cut from its finished reel (hook to outro). Scene timings come from the
"timeline" saved at build time; reels built before timelines were saved get them estimated from the
reel's length and the voice-library durations.

YouTube chapters (one per puzzle) go in the description. The video is uploaded as Private with no
scheduled time, so Varun checks it and makes it public (listed in the needs-your-action issue), and saved in bank["compilations"].

Usage:  python pipeline/compilation.py                     # the last 7 days of uploaded reels
        python pipeline/compilation.py --since 2026-12-05 --until 2026-12-11 [--no-upload]
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import urllib.request
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
from common import ASSETS, OUT, SFX, TEMPLATES, VOICE_CACHE, config, font, hex_rgb, load_bank, save_bank  # noqa: E402
from render import (back_out, countdown, ease_out, fit_text, is_key, paste, pill, radial_glow, rays,  # noqa: E402
                    read_audio, star, text_layer, tpl, word_layout, write_wav)

DUBAI = ZoneInfo("Asia/Dubai")
LW, LH, FPS = 1920, 1080, 30
WHITE = (255, 255, 255)
SOFT = (210, 220, 250)
CARD = 1.4                                         # seconds of the "PUZZLE n" card between puzzles


# ---------- timings ----------
def _cached_len(text):
    from voice import _provider, duration
    provider, voice = _provider()
    f = VOICE_CACHE / (hashlib.sha1(f"{provider}|{voice}|-3%|{text}".encode()).hexdigest()[:16] + ".mp3")
    return duration(f) if f.exists() else None


def timeline_for(p, reel_seconds):
    """Scene timings of a reel: saved at build time, or estimated for reels built before that."""
    tl = p.get("timeline")
    if tl and tl.get("template") == 2:
        return tl
    import build
    st = json.loads((ASSETS.parent / "config" / "script_template.json").read_text(encoding="utf-8"))
    sh = st["shared"]
    avg = lambda xs: sum(xs) / len(xs)  # noqa: E731
    hook = _cached_len(build.hook_for(p, st)[0]) or 2.3
    prompt = _cached_len(sh["prompt"][0]) or 3.1
    ri = avg([_cached_len(x) or 1.5 for x in sh["reveal_intro"]])
    outro = avg([_cached_len(x) or 2.0 for x in sh["outro"]])
    timer_s = config()["levels"][str(p["level"])]["timer_s"]
    intro, outro_min = 1.5, 3.0                    # the first template (reels built before 5 Dec, 11:20)
    known = intro + (hook + 0.35) + 0.5 + (prompt + 0.5 + timer_s + 0.4) + (ri + 0.5 + 0.9) + max(outro_min, outro + 1.0)
    spoken = max(1.0, reel_seconds - known)        # puzzle line + reveal line together
    lp = len(p["puzzle"])
    lr = len(p["answer"]) + len(p.get("reason", "")) + 8
    P = spoken * lp / (lp + lr)
    R = spoken - P
    t, out = 0.0, {}
    for name, d in (("intro", intro), ("hook", hook + 0.35), ("puzzle", P + 0.5),
                    ("timer", prompt + 0.5 + timer_s + 0.4), ("reveal", ri + 0.5 + R + 0.9),
                    ("outro", max(outro_min, outro + 1.0))):
        out[name] = [t, t + d]
        t += d
    out.update({"total": t, "cd_delay": prompt + 0.5, "ans_t": out["reveal"][0] + 0.35 + ri + 0.15,
                "puzzle_voice": P, "estimated": True})
    return out


# ---------- drawing ----------
_BG = {}


def background(tt):
    if "img" not in _BG:
        bg = Image.open(TEMPLATES / "background.png").convert("RGBA")
        s = LW / bg.width
        _BG["img"] = bg.resize((LW, int(bg.height * s)), Image.LANCZOS)
    bg = _BG["img"]
    y = int((bg.height - LH) / 2 + 60 * math.sin(tt * 0.12))
    frame = bg.crop((0, y, LW, y + LH)).copy()
    frame.alpha_composite(Image.new("RGBA", (LW, LH), (8, 12, 36, 70)))
    return frame


def card_box(frame, box, accent, alpha=1.0):
    layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle(box, 36, fill=(20, 26, 64, int(200 * alpha)), outline=(*accent, int(255 * alpha)), width=3)
    frame.alpha_composite(layer)


class Puzzle:
    """Everything drawn for one puzzle, prepared once."""

    def __init__(self, p, k, n, cfg):
        from visuals import emoji_png, sequence, strip_sequence
        from equations import is_equation, row_image
        from diagrams import draw as draw_diagram, has_diagram
        self.p, self.k, self.n = p, k, n
        lv = cfg["levels"][str(p["level"])]
        self.accent = hex_rgb(lv["accent"])
        self.timer_s = lv["timer_s"]
        self.chip = pill(f"LEVEL {p['level']} · {lv['name'].upper()}", font("Bold", 30), self.accent, (20, 24, 48), (30, 14))
        self.count = pill(f"PUZZLE {k} / {n}", font("Bold", 30), WHITE, (20, 24, 48), (30, 14))
        self.badge = Image.open(TEMPLATES / f"badge_{p['level']}.png").convert("RGBA")
        self.badge = self.badge.resize((360, int(self.badge.height * 360 / self.badge.width)), Image.LANCZOS)
        hook_line = p.get("hook_line") or ""
        from build import hook_for
        self.hook_small = text_layer([hook_for(p)[1]], font("Round", 50), 50, SOFT, 1500)
        tf, tl, ts = fit_text((p.get("title") or "CAN YOU SOLVE IT?").upper(), "Display", 1500, 300, 150, 80, 1.0)
        self.title = text_layer(tl, tf, ts, WHITE, 1600, 1.02)
        _ = hook_line
        # left card art
        self.art, self.eq = None, is_equation(p)
        if has_diagram(p):
            self.art = draw_diagram(p["diagram"], self.accent, 960, 420)
        elif self.eq:
            rows = [row_image(r, 130, self.accent, max_w=960) for r in p["rows"]]
            h = sum(r.height for r in rows) + 30 * (len(rows) - 1)
            self.art = Image.new("RGBA", (max(r.width for r in rows), h), (0, 0, 0, 0))
            y = 0
            for r in rows:
                self.art.alpha_composite(r, ((self.art.width - r.width) // 2, y))
                y += r.height + 30
            self.art = self.art.resize((int(self.art.width * min(1, 820 / self.art.height, 980 / self.art.width)),
                                        int(self.art.height * min(1, 820 / self.art.height, 980 / self.art.width))))
        else:
            from visuals import no_spoilers
            ems = no_spoilers([e for e in (p.get("visual_emojis") or []) if e], p)[:3]
            imgs = [x for x in (emoji_png(e, 170) for e in ems) if x is not None]
            if imgs:
                self.art = Image.new("RGBA", (len(imgs) * 210, 190), (0, 0, 0, 0))
                for i, im in enumerate(imgs):
                    self.art.alpha_composite(im, (i * 210 + 20, 10))
        seq = None if self.eq else sequence(p["puzzle"])
        text = "" if self.eq else (strip_sequence(p["puzzle"]) if seq else p["puzzle"])
        if seq:
            text = ", ".join(seq) + "  " + text
        text_h = 330 if self.art is not None else 640
        size = 64
        while True:
            pf = font("Round", size)
            self.words = word_layout(text, pf, size, 960, 1.3, None)   # no inline icons in landscape
            rows = len({round(wy) for _, _, wy, _ in self.words})
            if rows * size * 1.3 <= text_h or size <= 34:
                break
            size -= 4
        self.text_cy = 760 if self.art is not None else 590
        self.word_cache = {w: text_layer([w], pf, size, self.accent if is_key(w) else WHITE,
                                         int(pf.getlength(w)) + 40, 1.3) for w, *_ in self.words}
        weights = [max(2, len(w)) * (2.2 if any(c.isdigit() for c in w) else 1.0) for w, *_ in self.words]
        acc, self.starts = 0.0, []
        for wgt in weights:
            self.starts.append(acc / max(1e-6, sum(weights)))
            acc += wgt
        # reveal side
        shown = p["answer"]
        af, al, asz = fit_text(shown, "Display", 640, 220, 110, 46, 1.08)
        self.ans = text_layer(al, af, asz, WHITE, 700, 1.1)
        rf, rl, rsz = fit_text(p.get("reason", ""), "Round", 640, 200, 38, 26, 1.3)
        self.reason = text_layer(rl, rf, rsz, SOFT, 700, 1.3)
        self.ans_pill = pill("ANSWER", font("Display", 48), (255, 196, 40), (20, 24, 48), (44, 12))
        if has_diagram(p) and isinstance(p.get("answer_diagram"), dict):
            self.ans_art = draw_diagram(p["answer_diagram"], self.accent, 620, 250, base=p["diagram"])
        else:
            self.ans_art = emoji_png(p.get("answer_emoji") or "💡", 190)
        self.solve = text_layer(["Can you solve it?"], font("Display", 58), 58, WHITE, 700)
        self.prompt = pill("PAUSE  &  COMMENT", font("Display", 44), WHITE, (20, 24, 48), (40, 18))
        self.sparkle = star(40)

    def frame(self, tt, tl, frame):
        """Draw the puzzle at reel-time tt (seconds since the reel started)."""
        a = self.accent
        hook, puz, tim, rev = tl["hook"], tl["puzzle"], tl["timer"], tl["reveal"]
        # top bar
        paste(frame, self.count, LW - 90 - self.count.width / 2 - self.chip.width - 20, 70, 1.0)
        paste(frame, self.chip, LW - 90 - self.chip.width / 2, 70, 1.0)
        if hook[0] <= tt < puz[0] + 0.3:              # hook: title centred
            f = 1 - ease_out((tt - puz[0]) / 0.3)
            rays(frame, LW / 2, 560, tt * 0.6, a, 0.35 * f)
            hp = ease_out((tt - hook[0]) / 0.35)
            paste(frame, self.hook_small, LW / 2, 400, hp * f)
            paste(frame, self.title, LW / 2, 580, hp * f, 0.85 + 0.15 * back_out((tt - hook[0]) / 0.45))
            return frame
        if tt >= puz[0]:                              # left card: the question stays up to the end
            p_in = ease_out((tt - puz[0]) / 0.4)
            card_box(frame, (60, 140, 1160, 1030), a, p_in)
            if self.art is not None:
                ap = back_out((tt - puz[0] - 0.1) / 0.5)
                paste(frame, self.art, 610, 380 if not self.eq else 585, min(1, max(0, ap)), max(0.01, min(1.05, ap)))
            vdur = max(1.0, tl.get("puzzle_voice") or (puz[1] - puz[0] - 0.5))
            for i, (w, wx, wy, _) in enumerate(self.words):
                wt = puz[0] + 0.2 + vdur * 0.95 * self.starts[i]
                wp = ease_out((tt - wt) / 0.22)
                if wp > 0:
                    paste(frame, self.word_cache[w], 610 + wx, self.text_cy + wy + 20 * (1 - wp), wp)
        if puz[0] <= tt < tim[0]:                     # right: badge + "Can you solve it?"
            bp = back_out((tt - puz[0] - 0.2) / 0.5)
            paste(frame, self.badge, 1520, 420 + 10 * math.sin(tt * 2), min(1, max(0, bp)), max(0.01, min(1.05, bp)))
            paste(frame, self.solve, 1520, 700, ease_out((tt - puz[0] - 0.5) / 0.4))
        elif tim[0] <= tt < rev[0]:                   # right: pause + countdown
            pp = back_out((tt - tim[0]) / 0.4)
            paste(frame, self.prompt, 1520, 250, min(1, max(0, pp)), max(0.01, pp))
            ring, shake = countdown(max(tt, tim[0] + tl["cd_delay"]), tim[0] + tl["cd_delay"], self.timer_s, a)
            paste(frame, ring, 1520 + shake, 640, ease_out((tt - tim[0]) / 0.4), 0.85)
        elif tt >= rev[0]:                            # right: the answer
            ans_t = tl["ans_t"]
            q = back_out((tt - rev[0] - 0.2) / 0.4)
            paste(frame, self.ans_pill, 1520, 210, min(1, max(0, q)), max(0.01, min(1.1, q)))
            if tt >= ans_t:
                ce = tt - ans_t
                radial_glow(frame, 1520, 380, 260, (255, 196, 40), 0.5 * min(1, ce / 0.4))
                pa = back_out(ce / 0.5)
                paste(frame, self.ans, 1520, 380, min(1, pa), 0.6 + 0.4 * min(1.1, pa))
                if self.ans_art is not None:
                    ep = back_out((ce - 0.2) / 0.5)
                    paste(frame, self.ans_art, 1520, 640 + 8 * math.sin(ce * 3), min(1, max(0, ep)),
                          max(0.01, min(1.08, ep)))
                if ce < 0.9:
                    for j in range(10):
                        ang = j * 0.628
                        dd = 80 + 380 * ease_out(ce / 0.8)
                        paste(frame, self.sparkle, 1520 + dd * math.cos(ang), 380 + dd * 0.7 * math.sin(ang), 1 - ce / 0.9)
                paste(frame, self.reason, 1520, 900, ease_out((ce - 0.8) / 0.5))
            else:
                dots = "." * (1 + int((tt - rev[0]) * 3) % 3)
                paste(frame, text_layer([dots], font("Display", 100), 100, WHITE, 300), 1520, 380, 1.0)
        return frame


def top_brand(frame, logo_small, name):
    frame.alpha_composite(logo_small, (60, 30))
    paste(frame, name, 60 + logo_small.width + 20 + name.width / 2, 70, 1.0)


# ---------- assembling ----------
def encode(frames_fn, nframes, wav, out):
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{LW}x{LH}",
                            "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "20", "-pix_fmt", "yuv420p", "-af", "apad", "-c:a", "aac", "-b:a", "192k",
                            "-ar", "48000", "-ac", "2", "-shortest", str(out)], stdin=subprocess.PIPE)
    for i in range(nframes):
        enc.stdin.write(frames_fn(i / FPS).convert("RGB").tobytes())
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError(f"encoding {out.name} failed")


def sfx_track(seconds, events):
    """Music bed (short fades) + sound effects for a card, no voice."""
    import numpy as np
    from render import SR
    T = tpl()
    S = T["sounds"]
    n = int(seconds * SR)
    bed = read_audio(SFX / "bed.wav")
    track = np.tile(bed, int(math.ceil(n / len(bed))))[:n] * T.get("music_bed_gain", 0.10)
    f = min(int(0.25 * SR), n // 4)
    track[:f] *= np.linspace(0, 1, f)
    track[n - f:] *= np.linspace(1, 0, f)
    for t, k in events:
        clip = read_audio(SFX / S[k]["file"]) * S[k]["gain"]
        s = int(t * SR)
        e = min(n, s + len(clip))
        track[s:e] += clip[: e - s]
    return track / max(1.0, float(np.max(np.abs(track))) / 0.95)


def build_compilation(puzzles, since, until, workdir):
    cfg = config()
    n = len(puzzles)
    logo = Image.open(TEMPLATES / "logo.png").convert("RGBA")
    logo_small = logo.resize((80, 80), Image.LANCZOS)
    name = text_layer(["CURIOUS MINDS PUZZLES"], font("Display", 40), 40, WHITE, 700)
    gold = (255, 196, 40)
    parts, chapters, t_cursor = [], [], 0.0
    week = f"{dt.date.fromisoformat(since):%-d %b} – {dt.date.fromisoformat(until):%-d %b %Y}"

    # opening card (5 s)
    title = text_layer([f"{n} Puzzles to", "Test Your Brain"], font("Display", 130), 130, WHITE, 1700, 1.0)
    sub_ = text_layer([f"Curious Minds · week of {week}", "Pause, solve, and keep score!"], font("Round", 46), 46, SOFT, 1700, 1.3)

    def opening(tt):
        f = background(tt)
        rays(f, LW / 2, 470, tt * 0.8, gold, 0.5)
        paste(f, logo.resize((200, 200)), LW / 2, 200, ease_out(tt / 0.4), max(0.01, back_out(tt / 0.5)))
        paste(f, title, LW / 2, 520, ease_out((tt - 0.3) / 0.4), max(0.01, back_out((tt - 0.3) / 0.5)))
        paste(f, sub_, LW / 2, 800, ease_out((tt - 0.8) / 0.4))
        return f
    wav = workdir / "open.wav"
    write_wav(wav, sfx_track(5.0, [(0.0, "intro_sting"), (0.3, "celebration")]))
    encode(opening, int(5.0 * FPS), wav, workdir / "p000.mp4")
    parts.append(workdir / "p000.mp4")
    chapters.append((0.0, "Intro"))
    t_cursor = 5.0

    for k, p in enumerate(puzzles, 1):
        reel = workdir / f"{p['id']}.mp4"
        urllib.request.urlretrieve(p["video_url"], reel)
        secs = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                     str(reel)], capture_output=True, text=True, check=True).stdout)
        tl = timeline_for(p, secs)
        pz = Puzzle(p, k, n, cfg)
        # "PUZZLE k" card
        lv = cfg["levels"][str(p["level"])]
        big = text_layer([f"PUZZLE {k}"], font("Display", 160), 160, hex_rgb(lv["accent"]), 1600)
        small = text_layer([f"Level {p['level']} · {lv['name']}"], font("Round", 50), 50, SOFT, 1600)

        def card(tt, big=big, small=small):
            f = background(tt + 7 * k)
            top_brand(f, logo_small, name)
            paste(f, big, LW / 2, 480, ease_out(tt / 0.3), max(0.01, back_out(tt / 0.4)))
            paste(f, small, LW / 2, 640, ease_out((tt - 0.25) / 0.3))
            return f
        wav = workdir / f"c{k:03d}.wav"
        write_wav(wav, sfx_track(CARD, [(0.0, "puzzle_in")]))
        encode(card, int(CARD * FPS), wav, workdir / f"c{k:03d}.mp4")
        parts.append(workdir / f"c{k:03d}.mp4")
        chapters.append((t_cursor, f"Puzzle {k}: {(p.get('title') or p['puzzle'][:40]).title()}"))
        t_cursor += CARD
        # the puzzle itself: reel time hook start -> outro start, the reel's own sound
        t0, t1 = tl["hook"][0], tl["outro"][0]
        seg_wav = workdir / f"s{k:03d}.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", str(reel),
                        "-vn", "-ac", "1", "-ar", "48000", str(seg_wav)], check=True)

        def body(tt, pz=pz, tl=tl, t0=t0, k=k):
            f = background(tt + 7 * k + CARD)
            top_brand(f, logo_small, name)
            return pz.frame(t0 + tt, tl, f)
        encode(body, int((t1 - t0) * FPS), seg_wav, workdir / f"s{k:03d}.mp4")
        parts.append(workdir / f"s{k:03d}.mp4")
        t_cursor += t1 - t0
        print(f"{p['id']}: {t1 - t0:.1f}s" + (" (timings estimated)" if tl.get("estimated") else ""))

    # closing card (8 s)
    q = text_layer(["How many did", "you get?"], font("Display", 130), 130, WHITE, 1700, 1.0)
    c2 = pill(f"Comment your score out of {n}", font("Display", 52), WHITE, (20, 24, 48), (50, 20))
    fol = pill("+  SUBSCRIBE", font("Display", 64), gold, (20, 24, 48), (60, 24))
    daily = text_layer(["A new puzzle every day · a new compilation every week"], font("Medium", 40), 40, SOFT, 1700)

    def closing(tt):
        f = background(tt + 999)
        rays(f, LW / 2, 360, tt, gold, 0.5)
        paste(f, q, LW / 2, 330, ease_out(tt / 0.3), max(0.01, back_out(tt / 0.45)))
        paste(f, c2, LW / 2, 590, ease_out((tt - 0.5) / 0.3))
        pulse = 1 + 0.05 * math.sin(max(0, tt - 1.2) * 2 * math.pi * 1.4)
        paste(f, fol, LW / 2, 740, ease_out((tt - 0.9) / 0.3), max(0.01, back_out((tt - 0.9) / 0.4)) * pulse)
        paste(f, daily, LW / 2, 860, ease_out((tt - 1.3) / 0.3))
        paste(f, logo.resize((110, 110)), LW / 2 - 300, 975, ease_out((tt - 1.6) / 0.3))
        paste(f, name, LW / 2 + 40, 975, ease_out((tt - 1.7) / 0.3))
        return f
    wav = workdir / "close.wav"
    write_wav(wav, sfx_track(8.0, [(0.0, "outro_chime"), (0.9, "outro_pop")]))
    encode(closing, int(8.0 * FPS), wav, workdir / "p999.mp4")
    parts.append(workdir / "p999.mp4")
    chapters.append((t_cursor, "Your score"))

    lst = workdir / "parts.txt"
    lst.write_text("".join(f"file '{x.name}'\n" for x in parts))
    out = OUT / f"compilation-{since}.mp4"
    OUT.mkdir(exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                    "-movflags", "+faststart", str(out)], check=True, cwd=workdir)
    return out, chapters, week


def stamp(s):
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since")
    ap.add_argument("--until")
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args()
    today = dt.datetime.now(DUBAI).date()
    until = a.until or (today - dt.timedelta(days=1)).isoformat()
    since = a.since or (dt.date.fromisoformat(until) - dt.timedelta(days=6)).isoformat()
    bank = load_bank()
    chosen = [p for p in bank["puzzles"] if p.get("status") == "Uploaded" and p.get("video_url")
              and since <= (p.get("publish_date") or "") <= until]
    chosen.sort(key=lambda p: (p["publish_date"], p.get("publish_time") or ""))
    if len(chosen) < 3:
        print(f"Only {len(chosen)} uploaded reels between {since} and {until}; no compilation this week.")
        return
    with tempfile.TemporaryDirectory() as tmp:
        from pathlib import Path
        out, chapters, week = build_compilation(chosen, since, until, Path(tmp))
    n = len(chosen)
    title = f"{n} Brain Puzzles to Test Your IQ 🧩 Riddles, Logic & Business Puzzles ({week})"[:100]
    desc = (f"{n} puzzles from this week on Curious Minds Puzzles. Pause before each answer and keep score!\n\n"
            + "\n".join(f"{stamp(t)} {c}" for t, c in chapters)
            + "\n\nHow many did you get? Comment your score!\n\nNew puzzle every day, a new compilation every week.\n"
            "Instagram: https://www.instagram.com/curiousmindspuzzle/\nFacebook: https://www.facebook.com/curiousmindspuzzles\n\n"
            "#puzzles #brainteasers #riddles #iqtest #curiousminds\n\nEmoji art: Twemoji, CC-BY 4.0")
    rec = {"id": f"COMP-{since}", "since": since, "until": until, "puzzles": [p["id"] for p in chosen],
           "title": title, "description": desc, "built": dt.datetime.now(DUBAI).strftime("%Y-%m-%d %H:%M")}
    if os.environ.get("GITHUB_ACTIONS"):
        from build import release
        (rec["video_url"],) = release({"puzzle": title}, out, tag=rec["id"])
    if not a.no_upload and os.environ.get("YT_REFRESH_TOKEN"):
        from youtube_upload import upload
        try:
            rec["youtube_id"] = upload(str(out), title, desc, "private", None,
                                       ["puzzle compilation", "brain teasers", "riddles", "iq test", "logic puzzles"],
                                       )
            rec["status"] = "Uploaded"
        except Exception as e:
            rec["status"] = "Rendered"
            rec["youtube_error"] = f"{type(e).__name__}: {e}"[:200]
    bank.setdefault("compilations", [])
    bank["compilations"] = [c for c in bank["compilations"] if c["id"] != rec["id"]] + [rec]
    save_bank(bank)
    print(f"{rec['id']}: {len(chosen)} puzzles, {stamp(chapters[-1][0] + 8)} long; "
          + (f"https://youtu.be/{rec['youtube_id']}" if rec.get("youtube_id") else rec.get("youtube_error", "not uploaded")))


if __name__ == "__main__":
    main()
