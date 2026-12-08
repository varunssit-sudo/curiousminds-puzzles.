"""XLOOKUP reel v2 - Flow & Formula branding (Varun's review, 8 Dec 2026).
Instant hook with the result shown first, larger spreadsheet, zoomed formula bar, one argument at a time in its own
colour with an argument table, result right after Enter, one benefit at a time with an animated check, clean
captions with keyword highlights, one short branded outro.
Usage: python reel_xlookup_v2.py <words.json> <gap_seconds> <audio.mp3> <out.mp4>"""
import json, subprocess, sys, os, math
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
# Flow & Formula brand (from the profile logo): navy, Excel greens, arrow blue; Montserrat headings, Inter UI
NAVY = (12, 22, 41)
NAVY2 = (22, 36, 62)
GREEN = (33, 163, 102)
XL = (16, 124, 65)
ARROW = (56, 165, 238)
GOLD = (255, 205, 70)
WHITE = (255, 255, 255)
INK = (32, 33, 36)
GRIDC = (218, 220, 224)
HEADC = (241, 243, 244)
HANDLE = "@flowandformula"
TAG = "Small tips. Smarter work. Every day."
# one colour per formula argument (Excel-style reference colours + green for the text argument)
ARGC = [(52, 116, 235), (226, 72, 72), (150, 84, 206), (24, 150, 90)]

_f = {}
def M(size, w=800):
    k = ("m", size, w)
    if k not in _f: _f[k] = ImageFont.truetype(f"{HERE}/fonts/Montserrat-{w}.ttf", size)
    return _f[k]
def I(size, w="SemiBold"):
    k = ("i", size, w)
    if k not in _f: _f[k] = ImageFont.truetype(f"{HERE}/fonts/Inter-{w}.otf", size)
    return _f[k]
def MONO(size):
    k = ("mono", size)
    if k not in _f: _f[k] = ImageFont.truetype(f"{HERE}/fonts/DejaVuSansMono-Bold.ttf", size)
    return _f[k]

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def back(x):  # overshoot pop
    x = clamp(x); c = 1.7; return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def inout(x): x = clamp(x); return 3 * x * x - 2 * x * x * x
def p(t, a, d): return clamp((t - a) / d)
def mix(c1, c2, a): return tuple(int(c1[i] + (c2[i] - c1[i]) * a) for i in range(3))
def rgba(c, a): return tuple(c) + (int(255 * clamp(a)),)

# ---------------- logo (drawn from the profile mark: green sheet tile, fx, rising arrow) ----------------
def logo_tile(size):
    s = size; im = Image.new("RGBA", (s, s), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, s - 1, s - 1], int(s * 0.18), fill=GREEN)
    for k in (1, 2):
        d.line([(s * k / 3, s * 0.30), (s * k / 3, s * 0.94)], fill=(255, 255, 255, 110), width=max(1, s // 40))
        d.line([(s * 0.06, s * (0.30 + 0.21 * k)), (s * 0.94, s * (0.30 + 0.21 * k))], fill=(255, 255, 255, 110), width=max(1, s // 40))
    d.rounded_rectangle([s * 0.08, s * 0.08, s * 0.40, s * 0.30], int(s * 0.05), fill=WHITE)
    d.text((s * 0.24, s * 0.19), "fx", font=I(max(8, int(s * 0.17)), "Black"), fill=XL, anchor="mm")
    pts = [(s * 0.12, s * 0.86), (s * 0.38, s * 0.66), (s * 0.56, s * 0.72), (s * 0.86, s * 0.36)]
    d.line(pts, fill=ARROW, width=max(3, s // 11), joint="curve")
    ax, ay = pts[-1]; r = s * 0.13
    d.polygon([(ax + r * 0.35, ay - r * 0.55), (ax - r * 0.75, ay - r * 0.1), (ax + r * 0.1, ay + r * 0.8)], fill=ARROW)
    return im

def watermark(img, a=1.0):
    if a <= 0.01: return
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    d.rounded_rectangle([40, 84, 384, 148], 32, fill=(8, 16, 30, int(150 * a)))
    t = logo_tile(48);
    if a < 1: t.putalpha(t.getchannel("A").point(lambda v: int(v * a)))
    lay.alpha_composite(t, (52, 92))
    d.text((112, 116), "Flow & Formula", font=M(32, 800), fill=rgba(WHITE, 0.92 * a), anchor="lm")
    img.alpha_composite(lay)

# ---------------- timeline ----------------
def build_timeline(G):
    A = lambda s: s                 # audio part A (before the demo gap) keeps its timing
    B = lambda s: s + G - 0.10      # audio part B (benefits + CTA) moves back by the gap
    return dict(
        setup=3.55, colA=A(4.34), colB=A(6.3), task=A(7.98), how=A(10.9),
        click_f2=A(10.9), eq=A(11.3), demo=A(12.75),
        arg1=12.95, arg2=14.65, arg3=16.35, arg4=18.05, enter=19.55, result=19.62,
        benefits=B(13.0) - 0.15, b1=B(13.0), b2=B(14.2), b3=B(15.98), save=B(18.04), outro=B(19.16) - 0.1,
    )

# ---------------- Excel window (~12% larger than v1) ----------------
WX, WY, WW = 16, 404, 1048
TITLE_H, TABS_H, FB_H, HDR_H, ROW_H, RN_W = 58, 52, 64, 48, 70, 54
COLS = [("A", 198), ("B", 318), ("C", 30), ("D", 22), ("E", 186), ("F", 240)]
GX = WX + RN_W
GY = WY + TITLE_H + TABS_H + FB_H + HDR_H
NROWS = 10
WH_ = TITLE_H + TABS_H + FB_H + HDR_H + ROW_H * NROWS

def colx(ci): return GX + sum(c[1] for c in COLS[:ci])
def cell(ci, r):
    x = colx(ci); y = GY + (r - 1) * ROW_H
    return (x, y, x + COLS[ci][1], y + ROW_H)
def span(ci, r0, r1):
    a, b = cell(ci, r0), cell(ci, r1); return (a[0], a[1], b[2], b[3])
def ccenter(ci, r):
    a = cell(ci, r); return ((a[0] + a[2]) // 2, (a[1] + a[3]) // 2)

DATA = [("SUP-1012", "Contoso Ltd"), ("SUP-1025", "Fabrikam Inc"), ("SUP-1031", "Northwind Traders"),
        ("SUP-1047", "Litware Inc"), ("SUP-1053", "Proseware Inc"), ("SUP-1068", "Wingtip Traders"),
        ("SUP-1074", "Adventure Works"), ("SUP-1089", "Tailspin Logistics")]
LOOK = "SUP-1047"
ANSWER = dict(DATA)[LOOK]
MATCH_ROW = [d[0] for d in DATA].index(LOOK) + 2
ARGS = [("E2", "Supplier ID to find"), ("A2:A9", "Supplier ID column"),
        ("B2:B9", "Supplier name column"), ('"Not Found"', "Message if no match exists")]

def excel_base():
    pad = 24
    img = Image.new("RGBA", (WW + 2 * pad, WH_ + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([pad, pad + 8, pad + WW, pad + WH_ + 8], 22, fill=(0, 0, 0, 150))
    img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(16)))
    d = ImageDraw.Draw(img); ox, oy = pad, pad
    d.rounded_rectangle([ox, oy, ox + WW, oy + WH_], 20, fill=WHITE)
    d.rounded_rectangle([ox, oy, ox + WW, oy + TITLE_H + 20], 20, fill=XL)
    d.rectangle([ox, oy + TITLE_H, ox + WW, oy + TITLE_H + 20], fill=WHITE)
    d.rounded_rectangle([ox + 18, oy + 13, ox + 50, oy + 45], 6, fill=WHITE)
    d.text((ox + 34, oy + 29), "X", font=I(22, "Black"), fill=XL, anchor="mm")
    d.text((ox + WW // 2, oy + TITLE_H // 2), "Suppliers.xlsx  -  Excel", font=I(25, "SemiBold"), fill=WHITE, anchor="mm")
    y = oy + TITLE_H
    d.rectangle([ox, y, ox + WW, y + TABS_H], fill=(246, 247, 246))
    x = ox + 22
    for tab in ["File", "Home", "Insert", "Page Layout", "Formulas", "Data", "Review", "View"]:
        f = I(22, "SemiBold" if tab == "Home" else "Medium")
        d.text((x, y + TABS_H // 2), tab, font=f, fill=XL if tab == "Home" else (68, 68, 68), anchor="lm")
        tw = d.textlength(tab, font=f)
        if tab == "Home": d.rectangle([x, y + TABS_H - 6, x + tw, y + TABS_H - 3], fill=XL)
        x += tw + 30
    y += TABS_H
    d.rectangle([ox + 12, y + 11, ox + 116, y + FB_H - 11], outline=(200, 200, 200), fill=WHITE)
    d.text((ox + 138, y + FB_H // 2), "fx", font=I(25, "SemiBold"), fill=(110, 110, 110), anchor="lm")
    d.rectangle([ox + 176, y + 11, ox + WW - 12, y + FB_H - 11], outline=(200, 200, 200), fill=WHITE)
    y += FB_H
    gx, gy = GX - WX + ox, GY - WY + oy
    d.rectangle([ox, y, ox + WW, y + HDR_H], fill=HEADC)
    d.rectangle([ox, gy, gx, oy + WH_], fill=HEADC)
    for ci, (name, w) in enumerate(COLS):
        x0 = colx(ci) - WX + ox
        d.line([x0, y, x0, oy + WH_], fill=GRIDC)
        d.text((x0 + w // 2, y + HDR_H // 2), name, font=I(23, "Medium"), fill=(90, 90, 90), anchor="mm")
    for r in range(1, NROWS + 1):
        yy = gy + (r - 1) * ROW_H
        d.line([ox, yy, ox + WW, yy], fill=GRIDC)
        d.text((ox + RN_W // 2, yy + ROW_H // 2), str(r), font=I(22, "Medium"), fill=(90, 90, 90), anchor="mm")
    def put(ci, r, s, bold=False):
        a = cell(ci, r)
        d.text((a[0] - WX + ox + 14, (a[1] + a[3]) // 2 - WY + oy), s, font=I(27, "Bold" if bold else "Medium"), fill=INK, anchor="lm")
    put(0, 1, "Supplier ID", True); put(1, 1, "Supplier Name", True)
    put(4, 1, "Supplier ID", True); put(5, 1, "Supplier Name", True)
    for i, (a, b) in enumerate(DATA):
        put(0, i + 2, a); put(1, i + 2, b)
    put(4, 2, LOOK)
    return img, pad

def cursor(d, x, y):
    pts = [(0, 0), (0, 36), (9, 27), (16, 42), (22, 39), (16, 25), (28, 25)]
    pts = [(x + a, y + b) for a, b in pts]
    d.polygon(pts, fill=WHITE); d.line(pts + [pts[0]], fill=(0, 0, 0), width=2)

def dashed(d, box, col, t, w=5):
    x0, y0, x1, y1 = box; seg, off = 14, int(t * 40) % 28
    for (ax, ay), (bx, by) in [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]:
        L = max(abs(bx - ax), abs(by - ay)); k = -off
        while k < L:
            s0, s1 = max(0, k), min(L, k + seg)
            if s1 > s0:
                d.line([(ax + (bx - ax) * s0 / L, ay + (by - ay) * s0 / L), (ax + (bx - ax) * s1 / L, ay + (by - ay) * s1 / L)], fill=col, width=w)
            k += 2 * seg

# ---------------- formula state ----------------
def formula_parts(t, T):
    """List of (text, arg_index or None) typed so far."""
    if t < T["eq"]: return []
    parts = [("=" + "XLOOKUP("[: int(clamp((t - T["eq"]) / 0.9) * 8)], None)]
    if t >= T["arg1"] + 0.2: parts += [("E2", 0), (",", None)]
    if t >= T["arg2"] + 0.1:
        k = int(clamp((t - T["arg2"] - 0.1) / 0.6) * 7)
        parts += [("A2:A" + str(2 + k) if k else "A2", 1)]
        if t >= T["arg2"] + 0.8: parts += [(",", None)]
    if t >= T["arg3"] + 0.1:
        k = int(clamp((t - T["arg3"] - 0.1) / 0.6) * 7)
        parts += [("B2:B" + str(2 + k) if k else "B2", 2)]
        if t >= T["arg3"] + 0.8: parts += [(",", None)]
    if t >= T["arg4"] + 0.1:
        parts += [('"Not Found"'[: int(clamp((t - T["arg4"] - 0.1) / 0.8) * 11)], 3)]
        if t >= T["arg4"] + 1.0: parts += [(")", None)]
    return parts

def active_arg(t, T):
    if t < T["arg1"]: return -1
    if t < T["arg2"]: return 0
    if t < T["arg3"]: return 1
    if t < T["arg4"]: return 2
    if t < T["enter"]: return 3
    return 4  # all

# ---------------- captions: clean, outlined, selective keyword colour ----------------
KEYS = {"vlookup": GOLD, "xlookup": GREEN, "a": ARROW, "b": ARROW, "column": ARROW, "ids": ARROW, "id": ARROW,
        "left": GREEN, "right": GREEN, "exact": GREEN, "match": GREEN, "default": GREEN, "counting": GOLD,
        "flow": GREEN, "formula": GREEN, "save": GOLD, "switch": GOLD, "easy": GREEN, "name": ARROW, "names": ARROW}

def phrases(words):
    out, cur = [], []
    for w in words:
        cur.append(w)
        small = {"in", "a", "the", "and", "to", "for", "of", "or"}
        if w["w"][-1:] in ".!?" or (len(cur) >= 5 and w["w"].lower().strip(".,!?") not in small) or len(cur) >= 7:
            out.append(cur); cur = []
    if cur: out.append(cur)
    return out

def draw_captions(img, groups, t, y=1468):
    g = next((gg for gg in groups if gg[0]["s"] - 0.05 <= t <= gg[-1]["e"] + 0.2), None)
    if not g: return
    d = ImageDraw.Draw(img); f = M(54, 800)
    toks = [w["w"] for w in g]; sp = d.textlength(" ", font=f)
    widths = [d.textlength(s, font=f) for s in toks]
    lines, cur, cw = [], [], 0
    for i, w in enumerate(widths):
        if cur and cw + sp + w > 920: lines.append(cur); cur, cw = [], 0
        cw += (sp if cur else 0) + w; cur.append(i)
    lines.append(cur)
    for li, ln in enumerate(lines):
        lw = sum(widths[i] for i in ln) + sp * (len(ln) - 1); x = W / 2 - lw / 2
        for i in ln:
            w = g[i]; key = toks[i].lower().strip(".,!?\"'")
            spoken = t >= w["s"] - 0.03
            col = KEYS.get(key, WHITE) if spoken else (225, 228, 235)
            pop = 1.0
            d.text((x, y + li * 72), toks[i], font=f, fill=col, stroke_width=6, stroke_fill=(5, 10, 20))
            x += widths[i] + sp

# ---------------- scenes ----------------
def bg():
    img = Image.new("RGB", (W, H), NAVY); d = ImageDraw.Draw(img)
    for y in range(0, H, 6): d.rectangle([0, y, W, y + 6], fill=mix((10, 18, 34), (20, 34, 60), y / H))
    for i in range(-H, W, 96): d.line([(i, 0), (i + H, H)], fill=(24, 38, 64), width=1)
    return img.convert("RGBA")

def hook(img, t):
    """Instant: bold claim + the result already working (VLOOKUP vs XLOOKUP)."""
    d = ImageDraw.Draw(img)
    d.text((W // 2, 300), "STOP COUNTING", font=M(92, 900), fill=WHITE, anchor="mm")
    d.text((W // 2, 400), "COLUMNS!", font=M(92, 900), fill=GOLD, anchor="mm")
    d.text((W // 2, 500), "Use XLOOKUP instead.", font=M(56, 800), fill=GREEN, anchor="mm")
    # VLOOKUP card (column index circled + struck), XLOOKUP card (result)
    a = 1.0; b = ease(p(t, 0.35, 0.25))
    cy = 640
    d.rounded_rectangle([70, cy, 1010, cy + 200], 24, fill=(255, 255, 255))
    d.text((110, cy + 50), "VLOOKUP", font=M(34, 800), fill=(180, 60, 60), anchor="lm")
    fx = "=VLOOKUP(E2,A2:B9,2,FALSE)"
    d.text((110, cy + 130), fx, font=MONO(40), fill=INK, anchor="lm")
    pre = d.textlength("=VLOOKUP(E2,A2:B9,", font=MONO(40)); tw2 = d.textlength("2", font=MONO(40))
    if a > 0.01:
        cx0, cy0 = 110 + pre + tw2 / 2, cy + 130
        d.ellipse([cx0 - 34, cy0 - 34, cx0 + 34, cy0 + 34], outline=(226, 72, 72), width=6)
        d.text((cx0 + 50, cy0 - 70), "count columns?", font=I(28, "Bold"), fill=(226, 72, 72), anchor="lm")
    cy = 880
    yb = (1 - b) * 40
    d.rounded_rectangle([70, cy + yb, 1010, cy + 260 + yb], 24, fill=(232, 247, 238), outline=GREEN, width=4)
    d.text((110, cy + 50 + yb), "XLOOKUP", font=M(34, 800), fill=XL, anchor="lm")
    d.text((110, cy + 125 + yb), "=XLOOKUP(E2,A2:A9,B2:B9)", font=MONO(40), fill=INK, anchor="lm")
    if b > 0.01:
        d.text((110, cy + 200 + yb), "→", font=I(44, "Black"), fill=mix((232, 247, 238), XL, b), anchor="lm")
        d.text((170, cy + 200 + yb), "Litware Inc", font=M(44, 800), fill=mix((232, 247, 238), XL, b), anchor="lm")
        d.ellipse([880, cy + 168 + yb, 950, cy + 238 + yb], fill=mix((232, 247, 238), GREEN, b))
        d.text((915, cy + 203 + yb), "✓", font=I(44, "Black"), fill=mix(GREEN, WHITE, b), anchor="mm")

def benefit_card(img, t, t0, text, idx):
    a = back(p(t, t0, 0.35)); f = ease(p(t, t0, 0.25))
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    cx, cy = W // 2, 860
    r = 120 * a
    d.ellipse([cx - r, cy - 260 - r, cx + r, cy - 260 + r], fill=rgba(GREEN, f))
    # check mark draws itself
    k = clamp((t - t0 - 0.12) / 0.3)
    p1, p2, p3 = (cx - 52, cy - 262), (cx - 14, cy - 222), (cx + 58, cy - 304)
    if k > 0:
        if k < 0.4:
            q = k / 0.4; d.line([p1, (p1[0] + (p2[0] - p1[0]) * q, p1[1] + (p2[1] - p1[1]) * q)], fill=WHITE, width=22)
        else:
            q = (k - 0.4) / 0.6
            d.line([p1, p2], fill=WHITE, width=22)
            d.line([p2, (p2[0] + (p3[0] - p2[0]) * q, p2[1] + (p3[1] - p2[1]) * q)], fill=WHITE, width=22)
    yy = cy + (1 - f) * 40
    for i, ln in enumerate(text.split("\n")):
        d.text((cx, yy + i * 92), ln, font=M(78, 900), fill=rgba(WHITE, f), anchor="mm")
    # progress dots
    for i in range(3):
        d.ellipse([cx - 60 + i * 50 - 9, 1260 - 9, cx - 60 + i * 50 + 9, 1260 + 9], fill=rgba(GREEN if i <= idx else (70, 85, 110), 1))
    img.alpha_composite(lay)

def outro(img, t, t0):
    a = ease(p(t, t0, 0.3))
    lay = Image.new("RGBA", (W, H), rgba(NAVY, a)); d = ImageDraw.Draw(lay)
    s = int(210 * (0.85 + 0.15 * back(p(t, t0, 0.4))))
    tile = logo_tile(s); tile.putalpha(tile.getchannel("A").point(lambda v: int(v * a)))
    d.ellipse([W // 2 - 170, 560 - 170, W // 2 + 170, 560 + 170], fill=rgba(NAVY2, a))
    lay.alpha_composite(tile, (W // 2 - s // 2, 560 - s // 2))
    d.text((W // 2, 830), "Flow & Formula", font=M(88, 900), fill=rgba(WHITE, a), anchor="mm")
    d.text((W // 2, 905), "EXCEL · AUTOMATE · OFFICE", font=M(30, 700), fill=rgba((150, 170, 200), a), anchor="mm")
    d.text((W // 2, 990), TAG, font=M(40, 700), fill=rgba(GOLD, a), anchor="mm")
    b = ease(p(t, t0 + 0.35, 0.3))
    tw = d.textlength("Follow " + HANDLE, font=M(44, 800))
    d.rounded_rectangle([W // 2 - tw / 2 - 40, 1100, W // 2 + tw / 2 + 40, 1190], 45, fill=rgba(GREEN, b))
    d.text((W // 2, 1145), "Follow " + HANDLE, font=M(44, 800), fill=rgba(WHITE, b), anchor="mm")
    img.alpha_composite(lay)

def render(words_path, G, audio, out):
    G = float(G); T = build_timeline(G)
    words = json.load(open(words_path))["words"]
    shift = lambda w: dict(w, s=w["s"] + (G - 0.10 if w["s"] >= 12.8 else 0), e=w["e"] + (G - 0.10 if w["s"] >= 12.8 else 0))
    groups = phrases([shift(w) for w in words])
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", audio],
                               capture_output=True, text=True, check=True).stdout)
    end = min(dur, T["outro"] + 3.2)
    BG = bg(); XB, PAD = excel_base()
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                           "-i", "-", "-i", audio, "-t", f"{end:.2f}", "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
                           "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                           "-af", f"afade=t=out:st={end - 0.4:.2f}:d=0.4", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for fi in range(int(end * FPS)):
        t = fi / FPS
        img = BG.copy()
        if t < T["setup"]:
            hook(img, t)
        else:
            s = ease(p(t, T["setup"], 0.35))
            oy = int(WY - PAD + (1 - s) * 420); dy = oy - (WY - PAD)
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); lay.alpha_composite(XB, (WX - PAD, oy))
            L = ImageDraw.Draw(lay)
            C = lambda box: (box[0], box[1] + dy, box[2], box[3] + dy)
            aa = active_arg(t, T)
            editing = T["eq"] <= t < T["enter"]
            # setup highlights
            if T["colA"] - 0.1 <= t < T["click_f2"]:
                L.rectangle(C(span(0, 2, 9)), outline=ARROW, width=6)
            if T["colB"] - 0.1 <= t < T["click_f2"]:
                L.rectangle(C(span(1, 2, 9)), outline=GOLD, width=6)
            if T["task"] <= t < T["click_f2"] + 0.3:
                L.rectangle(C(cell(4, 2)), outline=ARROW, width=6)
                L.rectangle(C(cell(5, 2)), fill=(255, 243, 205))
                L.text(C(cell(5, 2))[:2], "", font=I(10))
                x0, y0, x1, y1 = C(cell(5, 2)); L.text(((x0 + x1) // 2, (y0 + y1) // 2), "?", font=I(34, "Black"), fill=(200, 120, 0), anchor="mm")
            # argument highlights: active one strong (tinted fill + dashed), earlier ones thin outline
            boxes = [cell(4, 2), span(0, 2, 9), span(1, 2, 9), None]
            if editing or T["enter"] <= t < T["benefits"]:
                for i, bx in enumerate(boxes):
                    if bx is None or aa < i: continue
                    if i == aa:
                        tint = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                        ImageDraw.Draw(tint).rectangle(C(bx), fill=ARGC[i] + (46,))
                        lay.alpha_composite(tint); L = ImageDraw.Draw(lay)
                        dashed(L, C(bx), ARGC[i], t, 6)
                    elif editing:
                        L.rectangle(C(bx), outline=ARGC[i], width=3)
            # F2 cell content
            f2 = C(cell(5, 2))
            if editing:
                L.rectangle(f2, fill=WHITE)
                txt = "".join(s_ for s_, _ in formula_parts(t, T))
                L.text((f2[0] + 8, (f2[1] + f2[3]) // 2), txt if len(txt) < 13 else "…" + txt[-12:], font=I(22, "SemiBold"), fill=INK, anchor="lm")
            if t >= T["result"]:
                fl = 1 - ease(p(t, T["result"], 1.2))
                L.rectangle(f2, fill=mix(WHITE, (198, 239, 206), 0.4 + 0.6 * fl))
                L.text((f2[0] + 14, (f2[1] + f2[3]) // 2), ANSWER, font=I(27, "Bold"), fill=(0, 97, 0), anchor="lm")
                g = ease(p(t, T["result"] + 0.2, 0.3))
                m = C((cell(0, MATCH_ROW)[0], cell(0, MATCH_ROW)[1], cell(1, MATCH_ROW)[2], cell(1, MATCH_ROW)[3]))
                L.rectangle(m, outline=mix(WHITE, GREEN, g), width=6)
            # selection + name box + formula bar
            if t < T["click_f2"]: sel, name = (0, 1), "A1"
            else: sel, name = (5, 2), "F2"
            sa = C(cell(*sel)); L.rectangle(sa, outline=XL, width=4); L.rectangle([sa[2] - 6, sa[3] - 6, sa[2] + 4, sa[3] + 4], fill=XL)
            fby = WY + TITLE_H + TABS_H + FB_H // 2 + dy
            L.text((WX + 64, fby), name, font=I(23, "SemiBold"), fill=INK, anchor="mm")
            parts = formula_parts(t, T) if editing else ([("=XLOOKUP(", None), ("E2", 0), (",", None), ("A2:A9", 1), (",", None), ("B2:B9", 2), (",", None), ('"Not Found"', 3), (")", None)] if t >= T["enter"] else [])
            xx = WX + 192
            for s_, ai in parts:
                L.text((xx, fby), s_, font=I(26, "SemiBold"), fill=ARGC[ai] if ai is not None else INK, anchor="lm")
                xx += L.textlength(s_, font=I(26, "SemiBold"))
            # cursor
            path = [(T["how"] - 0.6, ccenter(5, 6)), (T["click_f2"], ccenter(5, 2)), (T["arg1"], ccenter(5, 2)),
                    (T["arg1"] + 0.2, ccenter(4, 2)), (T["arg2"] - 0.25, ccenter(4, 2)), (T["arg2"] + 0.05, ccenter(0, 2)),
                    (T["arg2"] + 0.75, ccenter(0, 9)), (T["arg3"] - 0.25, ccenter(0, 9)), (T["arg3"] + 0.05, ccenter(1, 2)),
                    (T["arg3"] + 0.75, ccenter(1, 9)), (T["enter"], ccenter(1, 9)), (T["benefits"], ccenter(1, 9))]
            if path[0][0] <= t < T["benefits"]:
                for i in range(len(path) - 1):
                    (t0, a0), (t1, a1) = path[i], path[i + 1]
                    if t0 <= t < t1:
                        u = inout(p(t, t0, t1 - t0)); cx = a0[0] + (a1[0] - a0[0]) * u; cy = a0[1] + (a1[1] - a0[1]) * u + dy; break
                else:
                    cx, cy = path[-1][1][0], path[-1][1][1] + dy
                for ct in (T["click_f2"], T["arg1"] + 0.2, T["arg2"] + 0.05, T["arg3"] + 0.05):
                    if 0 <= t - ct < 0.3:
                        r = 10 + 36 * (t - ct) / 0.3
                        L.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(56, 165, 238, int(255 * (1 - (t - ct) / 0.3))), width=4)
                cursor(L, cx + 4, cy + 4)
            if t >= T["benefits"]:
                L.rectangle([0, 0, W, H], fill=NAVY + (int(235 * ease(p(t, T["benefits"], 0.3))),))
            img.alpha_composite(lay)
            d = ImageDraw.Draw(img)

            # zoomed formula bar callout (above the window) while entering and after Enter
            if T["eq"] - 0.1 <= t < T["benefits"]:
                z = ease(p(t, T["eq"] - 0.1, 0.25))
                box = [24, 196, W - 24, 372]
                d.rounded_rectangle(box, 22, fill=mix(NAVY, WHITE, z), outline=mix(NAVY, GREEN, z), width=4)
                d.text((60, 284), "fx", font=I(40, "Bold"), fill=mix(NAVY, (110, 110, 110), z), anchor="lm")
                pts = parts if parts else []
                fsz = 44
                total_w = sum(d.textlength(s_, font=MONO(fsz)) for s_, _ in pts)
                while total_w > W - 200 and fsz > 30:
                    fsz -= 2; total_w = sum(d.textlength(s_, font=MONO(fsz)) for s_, _ in pts)
                xx = 130
                for s_, ai in pts:
                    wdt = d.textlength(s_, font=MONO(fsz))
                    if ai is not None and (ai == aa or aa == 4):
                        d.rounded_rectangle([xx - 4, 254, xx + wdt + 4, 314], 10, fill=mix(WHITE, ARGC[ai], 0.18 if aa == 4 else 0.28))
                    d.text((xx, 284), s_, font=MONO(fsz), fill=(ARGC[ai] if ai is not None else INK) if z > 0.5 else mix(NAVY, WHITE, z), anchor="lm")
                    xx += wdt
                if editing and int(t * 2) % 2 == 0: d.line([xx + 4, 258, xx + 4, 310], fill=INK, width=3)
                # caption-free label under the callout

            # argument table (one row per argument, appearing as each is picked)
            if T["arg1"] <= t < T["benefits"]:
                ty = WY + WH_ + 46; rh = 66
                d.rounded_rectangle([40, ty - 8, W - 40, ty + rh * 4 + 8], 20, fill=(255, 255, 255))
                for i, (arg, meaning) in enumerate(ARGS):
                    t_i = [T["arg1"], T["arg2"], T["arg3"], T["arg4"]][i]
                    if t < t_i: continue
                    a = ease(p(t, t_i, 0.25)); y = ty + i * rh + (1 - a) * 14
                    on = (aa == i) or aa == 4
                    if aa == i: d.rounded_rectangle([50, y + 2, W - 50, y + rh - 2], 14, fill=mix(WHITE, ARGC[i], 0.16))
                    d.rounded_rectangle([66, y + 12, 296, y + rh - 12], 10, fill=mix(WHITE, ARGC[i], a))
                    d.text((181, y + rh // 2), arg, font=MONO(30), fill=WHITE, anchor="mm")
                    d.text((322, y + rh // 2), meaning, font=I(32, "Bold" if on else "SemiBold"), fill=mix(WHITE, INK, a), anchor="lm")
            # Enter key, then "it works" badge
            if T["enter"] - 0.25 <= t < T["result"]:
                a = ease(p(t, T["enter"] - 0.25, 0.15)); press = 7 if T["enter"] - 0.05 <= t < T["enter"] + 0.15 else 0
                kx, ky = W // 2, 1740
                d.rounded_rectangle([kx - 120, ky - 46 + press, kx + 120, ky + 54], 18, fill=(30, 30, 30))
                d.rounded_rectangle([kx - 120, ky - 54 + press, kx + 120, ky + 44 + press], 18, fill=mix(NAVY, WHITE, a))
                d.text((kx, ky - 5 + press), "Enter ↵", font=I(38, "Bold"), fill=INK, anchor="mm")
            if T["result"] <= t < T["benefits"]:
                a = back(p(t, T["result"], 0.3))
                d.rounded_rectangle([W // 2 - 250, 1740 - 40 * a, W // 2 + 250, 1740 + 40 * a], 40, fill=GREEN)
                if a > 0.6:
                    d.text((W // 2 - 190, 1740), "✓", font=I(40, "Black"), fill=WHITE, anchor="mm")
                    d.text((W // 2 + 20, 1740), "Found: " + ANSWER, font=M(38, 800), fill=WHITE, anchor="mm")
            # setup labels
            if T["setup"] <= t < T["eq"] - 0.1:
                lab = "Find the name for one supplier ID" if t >= T["task"] else "IDs in column A · names in column B"
                a = ease(p(t, T["task"] if t >= T["task"] else T["setup"], 0.2))
                d.text((W // 2, 290 + (1 - a) * 16), lab, font=M(42, 800), fill=mix(NAVY, WHITE, a), anchor="mm")

            # benefits, one at a time
            if T["benefits"] <= t < T["outro"]:
                items = [(T["b1"], "No counting\ncolumns"), (T["b2"], "Looks left\nor right"), (T["b3"], "Exact match\nby default")]
                cur = max(i for i, (ti, _) in enumerate(items) if t >= ti - 0.15) if t >= items[0][0] - 0.15 else 0
                ti, txt = items[cur]
                benefit_card(img, t, ti - 0.15, txt, cur)
                if t >= T["save"] - 0.1:
                    a = back(p(t, T["save"] - 0.1, 0.3))
                    d.rounded_rectangle([W // 2 - 230, 1380 - 50 * a, W // 2 + 230, 1380 + 50 * a], 50, fill=GOLD)
                    if a > 0.6: d.text((W // 2, 1380), "Save this tip", font=M(44, 900), fill=NAVY, anchor="mm")
            if t >= T["outro"]:
                outro(img, t, T["outro"])
        if t < T["outro"]:
            watermark(img, 1.0)
            draw_captions(img, groups, t)
        ff.stdin.write(img.convert("RGB").tobytes())
    ff.stdin.close(); ff.wait(); print(out, f"{end:.1f}s")


if __name__ == "__main__":
    render(*sys.argv[1:5])
