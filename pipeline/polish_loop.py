"""Gives an already-built reel the clean loop ending without re-voicing or re-rendering it.

Only the very end of the file changes: the reel fades from its outro to a soft, blurred version of its
opening frame, then into the opening frame itself, so the reel loops with no text overlapping.
  - reels that already end in a loop (built 5 Dec between 11:20 and 12:51, when the loop overlapped
    text): their last 0.6 s is replaced
  - reels built before the loop existed: 0.6 s is added at the end (sound padded with silence)
The new file replaces the old one on the puzzle's release under the same name, so links don't change.
"""
import math
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(__file__))
from common import media_gh, media_repo  # noqa: E402

W, H, FPS, LOOP = 1080, 1920, 30, 0.6


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def frames_of(path):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         stdout=subprocess.PIPE, bufsize=W * H * 3)
    size = W * H * 3
    while True:
        buf = p.stdout.read(size)
        if len(buf) < size:
            break
        yield Image.frombuffer("RGB", (W, H), buf)
    p.wait()


def one_frame(path, first=True):
    args = (["-i", str(path)] if first else ["-sseof", "-0.2", "-i", str(path), "-update", "1"])
    raw = subprocess.run(["ffmpeg", "-v", "error", *args, "-frames:v", "1" if first else "100", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    size = W * H * 3
    return Image.frombuffer("RGB", (W, H), raw[-size:] if not first else raw[:size])


def frame_count(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                          "stream=nb_read_packets", "-of", "csv=p=0", str(path)], capture_output=True, text=True,
                         check=True).stdout
    return int(out.strip())


def polish(src, dst):
    """Streams the reel frame by frame (a 45 s reel is too big to hold in memory)."""
    first, last = one_frame(src, True), one_frame(src, False)
    N = frame_count(src)
    n = int(LOOP * FPS)
    looped = float(np.abs(np.asarray(first, float) - np.asarray(last, float)).mean()) < 12
    keep = N - n if looped else N                      # drop the old overlapping blend, if there is one
    soft = Image.blend(first.filter(ImageFilter.GaussianBlur(28)), Image.new("RGB", (W, H), (10, 14, 40)), 0.35)
    total = (keep + n) / FPS
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-i", str(src), "-map", "0:v", "-map", "1:a",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                            "-af", "apad", "-t", f"{total:.3f}", "-c:a", "aac", "-b:a", "192k",
                            "-movflags", "+faststart", str(dst)], stdin=subprocess.PIPE)
    hold = None
    for i, f in enumerate(frames_of(src)):
        if i >= keep:
            break
        enc.stdin.write(f.tobytes())
        hold = f
    hold = hold.copy()
    for i in range(n):
        w = (i + 1) / n
        t = (Image.blend(hold, soft, ease(w * 2)) if w < 0.5 else
             Image.blend(soft, first, min(1.0, ease((w - 0.5) * 2) * 1.02)))
        enc.stdin.write(t.tobytes())
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("encoding failed")
    a2, b2 = one_frame(dst, True), one_frame(dst, False)
    check = float(np.abs(np.asarray(a2, float) - np.asarray(b2, float)).mean())
    return ("replaced the overlapping blend" if looped else "added the loop ending"), round(total, 1), round(check, 2)


def run(puzzles, log=print):
    for p in puzzles:
        url = p.get("video_url", "")
        if not url:
            log(f"{p['id']}: no reel file")
            continue
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "src.mp4", Path(tmp) / f"{p['id']}.mp4"
            urllib.request.urlretrieve(url, src)
            what, secs, check = polish(src, dst)
            tag, name = url.split("/")[-2], url.split("/")[-1]
            if name != dst.name:
                dst = dst.rename(Path(tmp) / name)
            if os.environ.get("GITHUB_ACTIONS"):
                media_gh("release", "upload", tag, str(dst), "-R", media_repo(), "--clobber")
            p["loop_polished"] = True
            log(f"{p['id']}: {what}, {secs}s, first vs last frame {check}/255")
