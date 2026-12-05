"""Diagram template for picture puzzles: one drawing kit, many puzzle shapes, same look in every reel.

A puzzle opts in with a "diagram" field in puzzles/bank.json (shown while the puzzle is read) and, if the
answer is best SHOWN, an "answer_diagram" (shown on the reveal card in place of the answer picture).

Diagram types (all sizes are worked out automatically):

  matchsticks   {"type": "matchsticks", "text": "6+4=4"}
                Digits 0-9 and + - = drawn as matchsticks (seven-segment). In an answer_diagram of the same
                length, matches that were ADDED glow gold and the empty spot a match was MOVED FROM shows as
                a faint ghost, worked out by comparing it with the puzzle's diagram.

  objects       {"type": "objects", "groups": [["🍊", 5], ["🐴", 3], ["🐶", 2], ["🐱", 4]]}
                Counting pictures: each group is a row of identical pictures (any emoji: apples, books,
                pens, oranges, horses, dogs, cats...). Optional "labels": ["A", "B"] per row.

  triangle_lines {"type": "triangle_lines", "lines": 2}
                A triangle with N lines from the top corner down to the base ("how many triangles?").

  dot_grid      {"type": "dot_grid", "n": 3, "path": [[0, 0], [3, 0], [0, 3], [0, 0], [2, 2]]}
                An n x n grid of dots; an optional path (grid units, may go outside the grid) is drawn
                as numbered connected lines, e.g. for the nine-dots answer.

  grid          {"type": "grid", "rows": 8, "cols": 8, "checker": true}
                A board of squares (chessboard when checker is true).

  coins         {"type": "coins", "rows": [1, 2, 3, 4], "highlight": [[0, 0], [3, 0], [3, 3]]}
                Coins in centred rows; highlighted coins (row, index) get an accent ring.

Every diagram is drawn on a transparent background in the channel colours, at twice the size and scaled
down for clean edges, and fitted inside the box it is given.
"""
from PIL import Image, ImageDraw, ImageFilter

WHITE = (255, 255, 255)
WOOD = (236, 190, 120)
WOOD_DARK = (176, 124, 62)
HEAD = (222, 58, 48)
GOLD = (255, 196, 40)
SS = 2                                             # supersampling factor

# seven-segment layout: a top, b top-right, c bottom-right, d bottom, e bottom-left, f top-left, g middle
DIGITS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd",
          "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg"}
SYMBOLS = {"+": "hv", "-": "h", "−": "h", "=": "ut"}   # h middle bar, v middle upright, u/t upper/lower bars


def has_diagram(p):
    return isinstance(p.get("diagram"), dict) and p["diagram"].get("type") in KINDS


def fit(img, max_w, max_h):
    s = min(max_w / img.width, max_h / img.height, 1.0)
    return img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.LANCZOS) if s < 1 else img


def _shadowed(img, blur=10, alpha=0.8):
    pad = blur * 3
    out = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", img.size, (6, 8, 24, 0))
    sh.putalpha(img.getchannel("A").point(lambda v: int(v * alpha)))
    out.alpha_composite(sh, (pad + 3, pad + 7))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(img, (pad, pad))
    return out


# ---------- matchsticks ----------
def _match(d, x0, y0, x1, y1, L, style="wood"):
    """One matchstick from (x0, y0) to (x1, y1); the head sits at the (x1, y1) end."""
    w = int(L * 0.16)
    if style == "ghost":
        d.line((x0, y0, x1, y1), fill=(255, 255, 255, 70), width=w)
        d.line((x0, y0, x1, y1), fill=(255, 255, 255, 140), width=max(2, w // 6))
        return
    if style == "gold":
        for r, a in ((w * 4, 70), (w * 3, 120), (w * 2, 170)):
            d.line((x0, y0, x1, y1), fill=(*GOLD, a), width=r)
    d.line((x0, y0, x1, y1), fill=WOOD_DARK, width=w + 4)
    d.line((x0, y0, x1, y1), fill=GOLD if style == "gold" else WOOD, width=w)
    hr = int(w * 0.95)
    d.ellipse((x1 - hr, y1 - hr, x1 + hr, y1 + hr), fill=HEAD)


def _segments(ch, x, y, L):
    """{segment: (x0, y0, x1, y1)} for one character cell whose top-left is (x, y)."""
    g = int(L * 0.10)
    if ch in DIGITS:
        pts = {"a": (x + g, y, x + L - g, y), "b": (x + L, y + g, x + L, y + L - g),
               "c": (x + L, y + L + g, x + L, y + 2 * L - g), "d": (x + g, y + 2 * L, x + L - g, y + 2 * L),
               "e": (x, y + L + g, x, y + 2 * L - g), "f": (x, y + g, x, y + L - g),
               "g": (x + g, y + L, x + L - g, y + L)}
        return pts, DIGITS[ch], L
    s = L * 0.8
    cy = y + L
    pts = {"h": (x, cy, x + s, cy), "v": (x + s / 2, cy - s / 2, x + s / 2, cy + s / 2),
           "u": (x, cy - L * 0.22, x + s, cy - L * 0.22), "t": (x, cy + L * 0.22, x + s, cy + L * 0.22)}
    return pts, SYMBOLS.get(ch, ""), s


def matchsticks(spec, accent, base=None):
    text = spec["text"].replace(" ", "")
    L = 150 * SS
    gap = int(L * 0.55)
    cells, x = [], gap
    for ch in text:
        pts, on, w = _segments(ch, x, gap, L)
        cells.append((ch, pts, set(on)))
        x += int(w) + gap
    img = Image.new("RGBA", (x, 2 * L + 2 * gap), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    before = None
    if base and base.get("type") == "matchsticks" and len(base["text"].replace(" ", "")) == len(text):
        before = [set(DIGITS.get(c, SYMBOLS.get(c, ""))) for c in base["text"].replace(" ", "")]
    for k, (ch, pts, on) in enumerate(cells):
        for seg, (x0, y0, x1, y1) in pts.items():
            was = before is not None and seg in before[k]
            if seg in on:
                _match(d, x0, y0, x1, y1, L, "gold" if before is not None and not was else "wood")
            elif was:
                _match(d, x0, y0, x1, y1, L, "ghost")
    return img


# ---------- counting pictures ----------
def objects(spec, accent, base=None):
    from visuals import emoji_png
    from common import font
    groups = spec.get("groups", [])
    labels = spec.get("labels", [])
    per_row = max(min(max((n for _, n in groups), default=1), 7), 1)
    size = 170 * SS if per_row <= 4 else 140 * SS
    gap = int(size * 0.18)
    lab_w = int(size * 0.9) if labels else 0
    rows = []
    for gi, (em, n) in enumerate(groups):
        pic = emoji_png(em, size // SS)
        if pic is None:
            continue
        pic = pic.resize((size, size), Image.LANCZOS)
        for start in range(0, n, per_row):
            rows.append((pic, min(per_row, n - start), labels[gi] if gi < len(labels) and start == 0 else ""))
    width = lab_w + per_row * size + (per_row - 1) * gap + 2 * gap
    img = Image.new("RGBA", (width, len(rows) * (size + gap) + gap), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for r, (pic, n, lab) in enumerate(rows):
        y = gap + r * (size + gap)
        x0 = lab_w + gap + (per_row - n) * (size + gap) // 2
        if lab:
            d.text((lab_w // 2 + gap // 2, y + size // 2), lab, font=font("Display", int(size * 0.55)),
                   fill=accent, anchor="mm")
        for i in range(n):
            tilt = (-5, 4, -3, 6, -4, 3, -6)[(r + i) % 7]
            img.alpha_composite(pic.rotate(tilt, resample=Image.BICUBIC), (x0 + i * (size + gap), y))
    return img


# ---------- line figures ----------
def triangle_lines(spec, accent, base=None):
    n = int(spec.get("lines", 2))
    W_, H_ = 900 * SS, 760 * SS
    pad = 50 * SS
    img = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    apex, bl, br = (W_ // 2, pad), (pad, H_ - pad), (W_ - pad, H_ - pad)
    w = 12 * SS
    for k in range(1, n + 1):                      # inner lines first, outline drawn on top
        bx = bl[0] + (br[0] - bl[0]) * k / (n + 1)
        d.line((apex, (bx, bl[1])), fill=(*accent, 255), width=w)
    d.line((apex, bl, br, apex), fill=WHITE, width=w, joint="curve")
    for pt in (apex, bl, br):
        d.ellipse((pt[0] - w, pt[1] - w, pt[0] + w, pt[1] + w), fill=WHITE)
    return img


def dot_grid(spec, accent, base=None):
    from common import font
    n = int(spec.get("n", 3))
    path = spec.get("path") or []
    xs = [0, n - 1] + [p[0] for p in path]
    ys = [0, n - 1] + [p[1] for p in path]
    step = 220 * SS
    pad = 70 * SS
    ox, oy = pad - min(xs) * step, pad - min(ys) * step
    img = Image.new("RGBA", (int((max(xs) - min(xs)) * step + 2 * pad), int((max(ys) - min(ys)) * step + 2 * pad)),
                    (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    P = lambda q: (ox + q[0] * step, oy + q[1] * step)  # noqa: E731
    if len(path) > 1:
        d.line([P(q) for q in path], fill=(*accent, 255), width=14 * SS, joint="curve")
    r = 30 * SS
    for i in range(n):
        for j in range(n):
            cx, cy = P((i, j))
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=WHITE)
    for k in range(len(path) - 1):                 # number each line at its middle
        (x0, y0), (x1, y1) = P(path[k]), P(path[k + 1])
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        d.ellipse((mx - 34 * SS, my - 34 * SS, mx + 34 * SS, my + 34 * SS), fill=(20, 24, 48))
        d.text((mx, my), str(k + 1), font=font("Display", 44 * SS), fill=accent, anchor="mm")
    return img


def grid(spec, accent, base=None):
    rows, cols = int(spec.get("rows", 8)), int(spec.get("cols", 8))
    cell = max(60, 760 // max(rows, cols)) * SS
    pad = 16 * SS
    img = Image.new("RGBA", (cols * cell + 2 * pad, rows * cell + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for r in range(rows):
        for c in range(cols):
            dark = spec.get("checker", True) and (r + c) % 2
            x, y = pad + c * cell, pad + r * cell
            d.rectangle((x, y, x + cell, y + cell), fill=(58, 66, 120) if dark else (236, 238, 250))
    d.rectangle((pad, pad, pad + cols * cell, pad + rows * cell), outline=(*accent, 255), width=8 * SS)
    return img


def coins(spec, accent, base=None):
    rows = spec.get("rows", [1, 2, 3, 4])
    hi = {tuple(h) for h in spec.get("highlight", [])}
    r = 70 * SS
    gap = 18 * SS
    widest = max(rows)
    W_ = widest * 2 * r + (widest - 1) * gap + 4 * gap
    img = Image.new("RGBA", (W_, len(rows) * (2 * r + gap) + 3 * gap), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for ri, n in enumerate(rows):
        y = 2 * gap + ri * (2 * r + gap) + r
        x0 = W_ / 2 - (n * 2 * r + (n - 1) * gap) / 2 + r
        for i in range(n):
            cx = x0 + i * (2 * r + gap)
            if (ri, i) in hi:
                d.ellipse((cx - r - 12 * SS, y - r - 12 * SS, cx + r + 12 * SS, y + r + 12 * SS),
                          outline=(*accent, 255), width=9 * SS)
            d.ellipse((cx - r, y - r, cx + r, y + r), fill=(196, 140, 30))
            d.ellipse((cx - r + 9 * SS, y - r + 9 * SS, cx + r - 9 * SS, y + r - 9 * SS), fill=GOLD)
            d.ellipse((cx - r * 0.55, y - r * 0.55, cx + r * 0.55, y + r * 0.55), outline=(214, 158, 36),
                      width=5 * SS)
    return img


KINDS = {"matchsticks": matchsticks, "objects": objects, "triangle_lines": triangle_lines,
         "dot_grid": dot_grid, "grid": grid, "coins": coins}


def draw(spec, accent, max_w, max_h, base=None, shadow=True):
    """The diagram as an RGBA image fitted inside max_w x max_h (base = the puzzle's diagram, for answers)."""
    img = KINDS[spec["type"]](spec, tuple(accent), base)
    img = img.resize((max(1, img.width // SS), max(1, img.height // SS)), Image.LANCZOS)
    img = fit(img, max_w, max_h)
    return _shadowed(img) if shadow else img
