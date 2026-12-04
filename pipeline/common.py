"""Shared paths, config and puzzle-bank helpers."""
import json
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
