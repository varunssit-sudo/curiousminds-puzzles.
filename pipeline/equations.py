"""Picture-equation puzzles ("🍎 + 🍎 = 12 ... 🍎 + 🍌 = ?").

Bank fields for this type:
  "type": "picture_equation",
  "rows": ["🍎 + 🍎 = 12", "🍌x4 + 🍌x4 = 8", "🍎 + 🍌x3 × 🍎 = ?"]
Tokens are separated by spaces. A picture token is an emoji, optionally followed by xN for a
group of N identical pictures (a bunch of 4 bananas, a stack of 3 books). Operators: + − × ÷.
The right-hand side is a number (may include $ and commas) or "?".
The "puzzle" field is the spoken line only; the rows are what appears on screen.
"""
import re

from PIL import Image, ImageDraw, ImageFilter

from common import font
from visuals import emoji_png

OPS = {"+", "−", "-", "×", "÷", "="}
_ITEM = re.compile(r"^(.+?)(?:x(\d+))?$")


def is_equation(p):
    return p.get("type") == "picture_equation" and bool(p.get("rows"))


def parse_row(row):
    """[('item', emoji, n) | ('op', '+') | ('num', '12') | ('q', '?'), ...]"""
    out = []
    for t in row.split():
        if t in OPS:
            out.append(("op", "−" if t == "-" else t))
        elif t == "?":
            out.append(("q", "?"))
        elif re.fullmatch(r"[\d$.,]+", t):
            out.append(("num", t))
        else:
            e, n = _ITEM.match(t).groups()
            out.append(("item", e, int(n or 1)))
    return out


def emojis_in(p):
    seen = []
    for r in p.get("rows", []):
        for tok in parse_row(r):
            if tok[0] == "item" and tok[1] not in seen:
                seen.append(tok[1])
    return seen


def check_text(p):
    """Full text version for the independent answer check (the spoken line leaves the counts out)."""
    lines = []
    for r in p["rows"]:
        parts = []
        for tok in parse_row(r):
            if tok[0] == "item":
                parts.append(tok[1] if tok[2] == 1 else f"[a group of {tok[2]} {tok[1]} pictures, worth {tok[2]} × {tok[1]}]")
            else:
                parts.append(tok[1])
        lines.append(" ".join(parts))
    return ("Picture equation puzzle. Each picture stands for a number. A group of N identical pictures is worth "
            "N times one picture. Use the normal order of operations (× and ÷ before + and −). "
            "What number replaces the question mark?\n" + "\n".join(lines))


def _group(e, n, size):
    """n copies of one emoji, overlapping slightly, as one picture."""
    im1 = emoji_png(e, size)
    if im1 is None:
        return None
    if n == 1:
        return im1
    step = int(size * 0.95)
    g = Image.new("RGBA", (size + step * (n - 1), size), (0, 0, 0, 0))
    for k in range(n):
        g.alpha_composite(im1, (k * step, 0))
    return g


def _shadow(layer, blur=8, off=(3, 6), alpha=0.85):
    pad = blur * 3
    out = Image.new("RGBA", (layer.width + pad * 2, layer.height + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", layer.size, (6, 8, 24, 0))
    sh.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    out.alpha_composite(sh, (pad + off[0], pad + off[1]))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(layer, (pad, pad))
    return out


def row_image(row, height, accent, max_w=980, white=(255, 255, 255)):
    """One equation row as an RGBA picture, scaled down to fit max_w."""
    size = int(height * 0.86)
    parts = []
    for tok in parse_row(row):
        if tok[0] == "item":
            g = _group(tok[1], tok[2], size)
            if g is not None:
                parts.append(g)
            continue
        if tok[0] == "q":
            d = int(height * 0.95)
            q = Image.new("RGBA", (d, d), (0, 0, 0, 0))
            qd = ImageDraw.Draw(q)
            qd.ellipse((0, 0, d - 1, d - 1), fill=(*accent, 255))
            qd.text((d / 2, d / 2 + d * 0.04), "?", font=font("Display", int(d * 0.72)), fill=white, anchor="mm")
            parts.append(q)
            continue
        txt = tok[1]
        f = font("Display", int(height * (0.62 if tok[0] == "op" else 0.72)))
        w = int(f.getlength(txt)) + 16
        im = Image.new("RGBA", (w, height), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((w / 2, height / 2), txt, font=f, fill=white, anchor="mm")
        parts.append(im)
    gap = int(height * 0.14)
    total = sum(p.width for p in parts) + gap * (len(parts) - 1)
    row_im = Image.new("RGBA", (max(1, total), height), (0, 0, 0, 0))
    x = 0
    for p in parts:
        row_im.alpha_composite(p, (x, (height - p.height) // 2))
        x += p.width + gap
    if row_im.width > max_w:
        sc = max_w / row_im.width
        row_im = row_im.resize((max_w, max(1, int(height * sc))), Image.LANCZOS)
    return _shadow(row_im)


def row_heights(n_rows):
    return {2: 210, 3: 190, 4: 165}.get(n_rows, 150)
