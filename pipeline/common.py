"""Shared paths, config and puzzle-bank helpers."""
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
TEMPLATES = ASSETS / "templates"
SFX = ASSETS / "sfx"
VOICE_CACHE = ASSETS / "voice"
FONTS = ASSETS / "fonts"
OUT = ROOT / "out"

W, H, FPS = 1080, 1920, 30


def config():
    return json.loads((ROOT / "config" / "channel.json").read_text(encoding="utf-8"))


def load_bank():
    return json.loads((ROOT / "puzzles" / "bank.json").read_text(encoding="utf-8"))


def save_bank(bank):
    (ROOT / "puzzles" / "bank.json").write_text(json.dumps(bank, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def playlists():
    p = ROOT / "config" / "playlists.json"
    return json.loads(p.read_text()) if p.exists() else {}


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


_FONT_CACHE = {}


def font(weight="Bold", size=60):
    """Poppins weights, plus "Display" (Lilita One, for headlines and numbers)
    and "Round"/"RoundBold" (Fredoka SemiBold/Bold, friendly body text)."""
    from PIL import ImageFont
    key = (weight, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    if weight == "Display":
        f = ImageFont.truetype(str(FONTS / "LilitaOne-Regular.ttf"), size)
    elif weight in ("Round", "RoundBold"):
        f = ImageFont.truetype(str(FONTS / "Fredoka-Variable.ttf"), size)
        f.set_variation_by_axes([600 if weight == "Round" else 700, 100])
    else:
        f = ImageFont.truetype(str(FONTS / f"Poppins-{weight}.ttf"), size)
    _FONT_CACHE[key] = f
    return f


SCREEN_SWAPS = {"→": "to", "->": "to", "≈": "~", "√": "root ", "✓": "OK"}


def screen_text(text):
    """Text for drawing: swaps characters the fonts can't draw (they would show as empty boxes)."""
    for a, b in SCREEN_SWAPS.items():
        text = text.replace(a, b)
    return text


def screen_puzzle(p):
    q = dict(p)
    for k in ("puzzle", "answer", "reason"):
        if isinstance(q.get(k), str):
            q[k] = screen_text(q[k])
    return q


# ---------- media hosting ----------
# Reels and posters must sit at PUBLIC links (Make and Instagram fetch them), while this repo can be private.
# When the MEDIA_TOKEN secret is set, every release (reel + poster, archives too) lives in the public media
# repo named in config/channel.json (channel.media_repo); without it they stay in this repo, as before.

def media_repo():
    if os.environ.get("MEDIA_TOKEN"):
        return config()["channel"].get("media_repo") or os.environ.get("GITHUB_REPOSITORY", "")
    return os.environ.get("GITHUB_REPOSITORY", "varunssit-sudo/curiousminds-puzzles.")


def media_gh(*args, check=True):
    """Run `gh` against the media repo with the token that can write to it."""
    env = dict(os.environ)
    if os.environ.get("MEDIA_TOKEN"):
        env["GH_TOKEN"] = os.environ["MEDIA_TOKEN"]
    r = subprocess.run(["gh", *args], capture_output=True, text=True, env=env)
    if check and r.returncode:
        raise RuntimeError(f"gh {' '.join(args[:3])}: {r.stderr.strip()[:300]}")
    return r.stdout
