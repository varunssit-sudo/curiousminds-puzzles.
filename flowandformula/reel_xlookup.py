"""XLOOKUP reel (production spec v1): recreated Excel, timed to the voiceover's word timings, word-by-word captions,
brand colours, music mix as the soundtrack.
Usage: python reel_xlookup.py <words.json> <audio.mp3> <out.mp4> [--preview SECONDS]"""
import json, subprocess, sys, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
BRAND = "365 OFFICE HACKS"
TAG = "Small Tips. Smarter Work. Every Day."
# brand colours (production_spec.md)
DEEP = (18, 59, 50)
XL = (23, 107, 69)
BLUE = (32, 164, 216)
WHITE = (255, 255, 255)
LIGHT = (244, 246, 245)
INK = (32, 33, 36)
GRIDC = (218, 220, 224)
HEADC = (240, 242, 241)
SEL = (16, 124, 65)
REF = [(64, 120, 230), (224, 72, 72), (150, 90, 200)]  # Excel's reference colours: blue, red, purple

_f = {}
def M(size, w=800):
    k = ("m", size, w)
    if k not in _f:
        _f[k] = ImageFont.truetype(f"{HERE}/fonts/Montserrat-{w}.ttf", size)
    return _f[k]
def I(size, w="SemiBold"):
    k = ("i", size, w)
    if k not in _f:
        _f[k] = ImageFont.truetype(f"{HERE}/fonts/Inter-{w}.otf", size)
    return _f[k]

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def inout(x): x = clamp(x); return 3 * x * x - 2 * x * x * x
def p(t, a, d): return clamp((t - a) / d)
def mix(c1, c2, a): return tuple(int(c1[i] + (c2[i] - c1[i]) * a) for i in range(3))

# ---------- timeline (seconds, from the voiceover's word timings) ----------
T = dict(setup=3.6, colA=4.42, colB=6.4, task=8.16, demo=11.1, click_f2=12.0, eq=14.14, xl=14.72,
         first=15.98, e2=17.0, next=18.34, dragA=19.6, then=21.4, dragB=22.6, final=24.42, typeNF=28.0,
         enter=30.42, result=30.75, reselect=31.9, why=34.96, b1=36.92, b2=38.58, b3=40.36, b4=42.74,
         compat=45.6, cta=50.7, close=56.5)

# ---------- Excel window geometry ----------
WX, WY, WW = 40, 470, 1000
TITLE_H, TABS_H, FB_H, HDR_H, ROW_H, RN_W = 56, 50, 58, 44, 62, 56
COLS = [("A", 168), ("B", 292), ("C", 52), ("D", 40), ("E", 168), ("F", 224)]
GX = WX + RN_W
GY = WY + TITLE_H + TABS_H + FB_H + HDR_H
NROWS = 10
WH_ = TITLE_H + TABS_H + FB_H + HDR_H + ROW_H * NROWS

def colx(ci):
    x = GX
    for i in range(ci):
        x += COLS[i][1]
    return x
def cell(ci, r):  # r is the 1-based Excel row
    x = colx(ci); y = GY + (r - 1) * ROW_H
    return (x, y, x + COLS[ci][1], y + ROW_H)
def ccenter(ci, r):
    a = cell(ci, r); return ((a[0] + a[2]) // 2, (a[1] + a[3]) // 2)

DATA = [("SUP-1012", "Contoso Ltd"), ("SUP-1025", "Fabrikam Inc"), ("SUP-1031", "Northwind Traders"),
        ("SUP-1047", "Litware Inc"), ("SUP-1053", "Proseware Inc"), ("SUP-1068", "Wingtip Traders"),
        ("SUP-1074", "Adventure Works"), ("SUP-1089", "Tailspin Logistics")]
LOOK = "SUP-1047"
ANSWER = dict(DATA)[LOOK]
MATCH_ROW = [d[0] for d in DATA].index(LOOK) + 2
FORMULA = '=XLOOKUP(E2,A2:A9,B2:B9,"Not Found")'

def formula_at(t):
    if t < T["eq"]: return ""
    s = "="
    s += "XLOOKUP("[: int(clamp((t - T["xl"]) / 0.45) * 8)]
    if t >= T["e2"]: s += "E2"
    if t >= T["e2"] + 0.6: s += ","
    if t >= T["dragA"]:
        k = int(clamp((t - T["dragA"]) / 0.9) * 7)
        s += "A2:A" + str(2 + k) if k else "A2"
    if t >= T["dragA"] + 1.2: s += ","
    if t >= T["dragB"]:
        k = int(clamp((t - T["dragB"]) / 0.9) * 7)
        s += "B2:B" + str(2 + k) if k else "B2"
    if t >= T["dragB"] + 1.2: s += ","
    if t >= T["typeNF"]:
        s += '"Not Found"'[: int(clamp((t - T["typeNF"]) / 1.4) * 11)]
    if t >= T["typeNF"] + 1.7: s += ")"
    return s

def arg_index(t):
    if t < T["first"]: return 0
    if t < T["next"]: return 0
    if t < T["then"]: return 1
    if t < T["final"]: return 2
    return 3

# ---------- static layers ----------
def bg_image():
    img = Image.new("RGB", (W, H), DEEP)
    d = ImageDraw.Draw(img)
    for y in range(0, H, 6):
        d.rectangle([0, y, W, y + 6], fill=mix((14, 47, 40), (22, 72, 60), y / H))
    for i in range(0, W + H, 90):  # faint diagonal grid, "spreadsheet" texture
        d.line([(i, 0), (i - H, H)], fill=(25, 70, 59), width=1)
    return img

def excel_base():
    img = Image.new("RGBA", (WW + 40, WH_ + 40), (0, 0, 0, 0))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([20, 26, WW + 20, WH_ + 26], 22, fill=(0, 0, 0, 120))
    img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(img)
    ox, oy = 20, 20
    d.rounded_rectangle([ox, oy, ox + WW, oy + WH_], 20, fill=WHITE)
    # title bar
    d.rounded_rectangle([ox, oy, ox + WW, oy + TITLE_H + 20], 20, fill=XL)
    d.rectangle([ox, oy + TITLE_H, ox + WW, oy + TITLE_H + 20], fill=WHITE)
    d.rounded_rectangle([ox + 18, oy + 12, ox + 50, oy + 44], 6, fill=WHITE)
    d.text((ox + 34, oy + 28), "X", font=I(22, "Black"), fill=XL, anchor="mm")
    d.text((ox + WW // 2, oy + TITLE_H // 2), "Suppliers.xlsx  -  Excel", font=I(24, "SemiBold"), fill=WHITE, anchor="mm")
    for i, c in enumerate(["–", "□", "✕"][:2]):
        d.text((ox + WW - 110 + i * 46, oy + TITLE_H // 2), c, font=I(24, "SemiBold"), fill=WHITE, anchor="mm")
    d.text((ox + WW - 24, oy + TITLE_H // 2), "x", font=I(24, "SemiBold"), fill=WHITE, anchor="mm")
    # ribbon tabs (collapsed ribbon, as Excel shows it)
    y = oy + TITLE_H
    d.rectangle([ox, y, ox + WW, y + TABS_H], fill=(246, 247, 246))
    x = ox + 22
    for tab in ["File", "Home", "Insert", "Page Layout", "Formulas", "Data", "Review", "View"]:
        f = I(21, "SemiBold" if tab == "Home" else "Medium")
        d.text((x, y + TABS_H // 2), tab, font=f, fill=XL if tab == "Home" else (68, 68, 68), anchor="lm")
        tw = d.textlength(tab, font=f)
        if tab == "Home":
            d.rectangle([x, y + TABS_H - 6, x + tw, y + TABS_H - 3], fill=XL)
        x += tw + 30
    d.line([ox, y + TABS_H, ox + WW, y + TABS_H], fill=GRIDC, width=1)
    # formula bar
    y += TABS_H
    d.rectangle([ox + 12, y + 10, ox + 120, y + FB_H - 10], outline=(200, 200, 200), width=1, fill=WHITE)
    d.text((ox + 140, y + FB_H // 2), "fx", font=I(24, "SemiBold"), fill=(110, 110, 110), anchor="lm")
    d.line([ox + 128, y + 12, ox + 128, y + FB_H - 12], fill=(210, 210, 210))
    d.rectangle([ox + 178, y + 10, ox + WW - 12, y + FB_H - 10], outline=(200, 200, 200), width=1, fill=WHITE)
    # column + row headers
    y += FB_H
    gx, gy = GX - WX + ox, GY - WY + oy
    d.rectangle([ox, y, ox + WW, y + HDR_H], fill=HEADC)
    d.rectangle([ox, gy, gx, oy + WH_], fill=HEADC)
    for ci, (name, w) in enumerate(COLS):
        x0 = colx(ci) - WX + ox
        d.line([x0, y, x0, oy + WH_], fill=GRIDC)
        d.text((x0 + w // 2, y + HDR_H // 2), name, font=I(22, "Medium"), fill=(90, 90, 90), anchor="mm")
    for r in range(1, NROWS + 1):
        yy = gy + (r - 1) * ROW_H
        d.line([ox, yy, ox + WW, yy], fill=GRIDC)
        d.text((ox + RN_W // 2, yy + ROW_H // 2), str(r), font=I(21, "Medium"), fill=(90, 90, 90), anchor="mm")
    d.line([gx, y, gx, oy + WH_], fill=GRIDC)
    # cell contents
    def put(ci, r, s, bold=False, col=INK):
        a = cell(ci, r)
        d.text((a[0] - WX + ox + 14, (a[1] + a[3]) // 2 - WY + oy), s, font=I(24, "Bold" if bold else "Medium"),
               fill=col, anchor="lm")
    put(0, 1, "Supplier ID", True); put(1, 1, "Supplier Name", True)
    put(4, 1, "Supplier ID", True); put(5, 1, "Supplier Name", True)
    for i, (a, b) in enumerate(DATA):
        put(0, i + 2, a); put(1, i + 2, b)
    put(4, 2, LOOK)
    return img

def cursor(d, x, y, s=1.0):
    pts = [(0, 0), (0, 34), (9, 26), (15, 40), (21, 37), (15, 24), (27, 24)]
    pts = [(x + px * s, y + py * s) for px, py in pts]
    d.polygon(pts, fill=WHITE, outline=(0, 0, 0))
    d.line(pts + [pts[0]], fill=(0, 0, 0), width=2)

def dashed_rect(d, box, col, t, w=4):
    x0, y0, x1, y1 = box
    seg, off = 14, int(t * 40) % 28
    for edge in [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]:
        (ax, ay), (bx, by) = edge
        L = max(abs(bx - ax), abs(by - ay))
        k = -off
        while k < L:
            s0, s1 = max(0, k), min(L, k + seg)
            if s1 > s0:
                fx = lambda u: (ax + (bx - ax) * u / L, ay + (by - ay) * u / L)
                d.line([fx(s0), fx(s1)], fill=col, width=w)
            k += 2 * seg

def wrap(d, text, font, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if d.textlength(test, font=font) <= maxw or not cur:
            cur = test
        else:
            lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

# ---------- captions ----------
def caption_groups(words):
    groups, cur = [], []
    for w in words:
        cur.append(w)
        end = w["w"][-1:] in ".!?," or len(cur) >= 4
        if end:
            groups.append(cur); cur = []
    if cur: groups.append(cur)
    return groups

def draw_caption(img, groups, t):
    g = None
    for gg in groups:
        if gg[0]["s"] - 0.05 <= t <= gg[-1]["e"] + 0.25:
            g = gg
    if not g: return
    d = ImageDraw.Draw(img)
    f = M(58, 800)
    words = [w["w"] for w in g]
    sp = d.textlength(" ", font=f)
    widths = [d.textlength(w, font=f) for w in words]
    lines, cur, cw = [], [], 0
    for i, w in enumerate(widths):
        if cur and cw + sp + w > 900:
            lines.append(cur); cur, cw = [], 0
        cw += (sp if cur else 0) + w; cur.append(i)
    if cur: lines.append(cur)
    y = 1440
    tot_h = len(lines) * 76
    maxw = max(sum(widths[i] for i in ln) + sp * (len(ln) - 1) for ln in lines)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.rounded_rectangle([W // 2 - maxw / 2 - 30, y - 18, W // 2 + maxw / 2 + 30, y + tot_h + 10], 18, fill=(0, 0, 0, 205))
    img.alpha_composite(ov)
    for li, ln in enumerate(lines):
        lw = sum(widths[i] for i in ln) + sp * (len(ln) - 1)
        x = W / 2 - lw / 2
        for i in ln:
            w = g[i]
            on = w["s"] - 0.03 <= t
            col = BLUE if (w["s"] - 0.03 <= t <= w["e"] + 0.05) else (WHITE if on else (200, 200, 200))
            d.text((x, y + li * 76), words[i], font=f, fill=col)
            x += widths[i] + sp

# ---------- scenes ----------
def headline(img, lines, t0, t, y=250, size=72, col=WHITE, accent=None):
    d = ImageDraw.Draw(img)
    a = ease(p(t, t0, 0.35))
    if a <= 0.01: return
    for i, s in enumerate(lines):
        f = M(size, 900 if i == 0 else 800)
        c = accent if (accent and i == 0) else col
        yy = y + i * (size + 18) + (1 - a) * 40
        d.text((W // 2, yy), s, font=f, fill=mix(DEEP, c, a), anchor="mm")

def pill(img, text, t0, t, y=180, colr=BLUE):
    d = ImageDraw.Draw(img)
    a = ease(p(t, t0, 0.3))
    if a <= 0.01: return
    f = I(30, "Bold")
    tw = d.textlength(text, font=f)
    x0 = W // 2 - tw // 2 - 26
    yy = y + (1 - a) * 20
    d.rounded_rectangle([x0, yy, x0 + tw + 52, yy + 56], 28, fill=mix(DEEP, colr, a))
    d.text((W // 2, yy + 28), text, font=f, fill=mix(DEEP, WHITE, a), anchor="mm")

def brand_mark(img):
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([56, 96, 92, 132], 8, fill=XL)
    d.text((74, 114), "365", font=M(15, 900), fill=WHITE, anchor="mm")
    d.text((104, 114), BRAND, font=M(26, 800), fill=WHITE, anchor="lm")

def render(words_path, audio, out, preview=None):
    words = json.load(open(words_path))["words"]
    groups = caption_groups(words)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", audio],
                               capture_output=True, text=True, check=True).stdout)
    if preview: dur = min(dur, preview)
    BG = bg_image().convert("RGBA")
    XBASE = excel_base()
    nfr = int(dur * FPS)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", audio, "-t", f"{dur:.2f}", "-map", "0:v", "-map", "1:a",
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for fi in range(nfr):
        t = fi / FPS
        img = BG.copy()
        d = ImageDraw.Draw(img)
        if t < T["setup"]:
            # HOOK: big animated headline on deep green
            a = ease(p(t, 0.0, 0.4))
            f = M(112, 900)
            d.text((W // 2, 760 - (1 - a) * 60), "Still using", font=M(84, 800), fill=mix(DEEP, WHITE, a), anchor="mm")
            d.text((W // 2, 880 - (1 - a) * 60), "VLOOKUP?", font=f, fill=mix(DEEP, (255, 210, 80), a), anchor="mm")
            b = ease(p(t, 1.82, 0.35))
            d.text((W // 2, 1060 + (1 - b) * 30), "Here's why it's time", font=M(64, 800), fill=mix(DEEP, WHITE, b), anchor="mm")
            d.text((W // 2, 1140 + (1 - b) * 30), "to switch!", font=M(64, 800), fill=mix(DEEP, WHITE, b), anchor="mm")
            c = ease(p(t, 2.6, 0.4))
            tw = d.textlength("XLOOKUP", font=M(70, 900))
            if c > 0.01: d.rounded_rectangle([W // 2 - tw / 2 - 30, 1250, W // 2 + tw / 2 + 30, 1350], 20, fill=mix(DEEP, BLUE, c))
            if c > 0.01: d.text((W // 2, 1300), "XLOOKUP", font=M(70, 900), fill=mix(DEEP, WHITE, c), anchor="mm")
            brand_mark(img)
            draw_caption(img, groups, t)
            ff.stdin.write(img.convert("RGB").tobytes()); continue

        # Excel window slides in
        s = ease(p(t, T["setup"], 0.5))
        dim = 0.0
        if T["why"] - 0.2 <= t:
            dim = ease(p(t, T["why"] - 0.2, 0.5)) * 0.72
        ox = WX - 20; oy = int(WY - 20 + (1 - s) * 500)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        layer.alpha_composite(XBASE, (ox, oy))
        L = ImageDraw.Draw(layer)
        dy = oy - (WY - 20)
        def C(ci, r):
            a = cell(ci, r); return (a[0], a[1] + dy, a[2], a[3] + dy)

        # selected cell / name box / formula bar
        if t < T["click_f2"]:
            sel, name = (0, 1), "A1"
        elif t < T["enter"] + 0.2:
            sel, name = (5, 2), "F2"
        elif t < T["reselect"]:
            sel, name = (5, 3), "F3"
        else:
            sel, name = (5, 2), "F2"
        fbx, fby = WX + 178 + 14, WY + TITLE_H + TABS_H + FB_H // 2 + dy
        L.text((WX + 66, fby), name, font=I(22, "SemiBold"), fill=INK, anchor="mm")
        ftxt = formula_at(t)
        editing = T["eq"] <= t < T["enter"]
        if t >= T["reselect"]: ftxt = FORMULA
        elif t >= T["enter"]: ftxt = ""
        L.text((fbx, fby), ftxt, font=I(26, "SemiBold"), fill=INK, anchor="lm")

        # setup highlights: column A then column B, then the task cells
        if T["colA"] - 0.1 <= t < T["demo"]:
            a = ease(p(t, T["colA"] - 0.1, 0.3))
            box = (C(0, 2)[0], C(0, 2)[1], C(0, 9)[2], C(0, 9)[3])
            L.rectangle(box, outline=mix(WHITE, BLUE, a), width=5)
        if T["colB"] - 0.1 <= t < T["demo"]:
            a = ease(p(t, T["colB"] - 0.1, 0.3))
            box = (C(1, 2)[0], C(1, 2)[1], C(1, 9)[2], C(1, 9)[3])
            L.rectangle(box, outline=mix(WHITE, (255, 170, 40), a), width=5)
        if T["task"] <= t < T["click_f2"] + 0.5:
            a = ease(p(t, T["task"], 0.3))
            L.rectangle(C(4, 2), outline=mix(WHITE, BLUE, a), width=5)
            L.rectangle(C(5, 2), fill=mix(WHITE, (255, 243, 205), a))
            L.text((C(5, 2)[0] + 112, (C(5, 2)[1] + C(5, 2)[3]) // 2), "?", font=I(30, "Black"), fill=mix(WHITE, (200, 120, 0), a), anchor="mm")

        # reference colouring while building the formula (Excel colours each referenced range)
        if editing:
            if t >= T["e2"]:
                dashed_rect(L, C(4, 2), REF[0], t)
            if t >= T["dragA"]:
                k = 2 + int(clamp((t - T["dragA"]) / 0.9) * 7)
                dashed_rect(L, (C(0, 2)[0], C(0, 2)[1], C(0, k)[2], C(0, k)[3]), REF[1], t)
            if t >= T["dragB"]:
                k = 2 + int(clamp((t - T["dragB"]) / 0.9) * 7)
                dashed_rect(L, (C(1, 2)[0], C(1, 2)[1], C(1, k)[2], C(1, k)[3]), REF[2], t)
            # in-cell text while typing
            a = C(5, 2)
            L.rectangle(a, fill=WHITE)
            shown = ftxt if len(ftxt) < 16 else "…" + ftxt[-15:]
            L.text((a[0] + 10, (a[1] + a[3]) // 2), shown, font=I(21, "SemiBold"), fill=INK, anchor="lm")
            # syntax tooltip, current argument in bold
            if t >= T["xl"] + 0.5:
                args = ["lookup_value", "lookup_array", "return_array", "[if_not_found]", "[match_mode]", "[search_mode]"]
                ai = arg_index(t)
                tx, ty = C(3, 3)[0] - 520, C(5, 3)[1] + 10
                tx = 120
                parts = [("XLOOKUP(", False)] + [(a_ + (", " if i < 5 else ""), i == ai) for i, a_ in enumerate(args)] + [(")", False)]
                fnt, fb = I(20, "Medium"), I(20, "Black")
                totw = sum(L.textlength(s_, font=fb if b_ else fnt) for s_, b_ in parts)
                lines_, cur, cw = [], [], 0
                for s_, b_ in parts:
                    w_ = L.textlength(s_, font=fb if b_ else fnt)
                    if cw + w_ > 800 and cur:
                        lines_.append(cur); cur, cw = [], 0
                    cur.append((s_, b_)); cw += w_
                lines_.append(cur)
                bw = max(sum(L.textlength(s_, font=fb if b_ else fnt) for s_, b_ in ln) for ln in lines_)
                L.rectangle([tx, ty, tx + bw + 28, ty + 16 + 30 * len(lines_)], fill=(255, 255, 225), outline=(150, 150, 150))
                for li, ln in enumerate(lines_):
                    xx = tx + 14
                    for s_, b_ in ln:
                        L.text((xx, ty + 10 + li * 30), s_, font=fb if b_ else fnt, fill=INK)
                        xx += L.textlength(s_, font=fb if b_ else fnt)

        # result
        if t >= T["result"]:
            a = C(5, 2)
            fl = 1 - ease(p(t, T["result"], 0.9))
            L.rectangle(a, fill=mix(WHITE, (198, 239, 206), max(fl, 0.35 if t < T["why"] else 0)))
            L.text((a[0] + 14, (a[1] + a[3]) // 2), ANSWER, font=I(24, "Bold"), fill=(0, 97, 0), anchor="lm")
            if t < T["why"]:
                g = ease(p(t, T["result"] + 0.3, 0.4))
                m1 = C(0, MATCH_ROW); m2 = C(1, MATCH_ROW)
                L.rectangle((m1[0], m1[1], m2[2], m2[3]), outline=mix(WHITE, (0, 150, 70), g), width=5)
        # selection border
        sa = C(*sel)
        L.rectangle(sa, outline=SEL, width=4)
        L.rectangle([sa[2] - 6, sa[3] - 6, sa[2] + 4, sa[3] + 4], fill=SEL)

        # cursor path
        pts = [(T["demo"], ccenter(5, 6)), (T["click_f2"], ccenter(5, 2)), (T["first"], ccenter(5, 2)),
               (T["e2"], ccenter(4, 2)), (T["next"], ccenter(4, 2)), (T["dragA"], ccenter(0, 2)),
               (T["dragA"] + 0.9, ccenter(0, 9)), (T["then"], ccenter(0, 9)), (T["dragB"], ccenter(1, 2)),
               (T["dragB"] + 0.9, ccenter(1, 9)), (T["final"], ccenter(1, 9)), (T["reselect"] - 0.6, ccenter(5, 5)),
               (T["reselect"], ccenter(5, 2)), (T["why"], ccenter(5, 2))]
        if T["demo"] <= t < T["why"]:
            for i in range(len(pts) - 1):
                (t0, a0), (t1, a1) = pts[i], pts[i + 1]
                if t0 <= t < t1:
                    u = inout(p(t, t0, min(0.6, t1 - t0)))
                    if t1 - t0 <= 1.0: u = inout(p(t, t0, t1 - t0))
                    cx = a0[0] + (a1[0] - a0[0]) * u; cy = a0[1] + (a1[1] - a0[1]) * u + dy
                    break
            else:
                cx, cy = pts[-1][1][0], pts[-1][1][1] + dy
            for ct in (T["click_f2"], T["e2"], T["dragA"], T["dragB"], T["reselect"]):
                if 0 <= t - ct < 0.35:
                    r = 10 + 40 * (t - ct) / 0.35
                    L.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(32, 164, 216, int(255 * (1 - (t - ct) / 0.35))), width=4)
            cursor(L, cx + 4, cy + 4)
        # dim for benefits
        if dim:
            L.rectangle([0, 0, W, H], fill=(10, 30, 25, int(255 * dim)))
        img.alpha_composite(layer)
        d = ImageDraw.Draw(img)

        # headline / step pills above the window
        if t < T["demo"]:
            headline(img, ["Supplier IDs in A,", "names in B"] if t < T["task"] else ["Find the name", "for one supplier ID"],
                     T["setup"] if t < T["task"] else T["task"], t, y=280, size=62)
        elif t < T["why"]:
            if t < T["eq"] - 0.4: lab, t0 = "Select the result cell F2", T["click_f2"] - 0.2
            elif t < T["first"]: lab, t0 = "Type =XLOOKUP(", T["eq"] - 0.4
            elif t < T["next"]: lab, t0 = "1 · The ID you're searching for", T["first"]
            elif t < T["then"]: lab, t0 = "2 · The supplier ID column", T["next"]
            elif t < T["final"]: lab, t0 = "3 · The supplier name column", T["then"]
            elif t < T["enter"]: lab, t0 = "4 · If there's no match", T["final"]
            else: lab, t0 = "Press Enter", T["enter"]
            if t >= T["demo"] + 0.0:
                pill(img, lab, t0, t, y=300)
            if t >= T["result"]:
                headline(img, ["Found it instantly"], T["result"] + 0.2, t, y=230, size=54, col=(255, 210, 80))
            # Enter keycap
            if T["enter"] - 0.05 <= t < T["enter"] + 1.1:
                a = ease(p(t, T["enter"] - 0.05, 0.2)); press = 6 if T["enter"] + 0.1 <= t < T["enter"] + 0.35 else 0
                kx, ky = W // 2, 1290
                d.rounded_rectangle([kx - 120, ky - 50 + press, kx + 120, ky + 58], 18, fill=(30, 30, 30))
                d.rounded_rectangle([kx - 120, ky - 58 + press, kx + 120, ky + 46 + press], 18, fill=mix(DEEP, WHITE, a))
                d.text((kx, ky - 6 + press), "Enter  ↵", font=I(38, "Bold"), fill=INK, anchor="mm")

        # benefits
        if T["why"] <= t < T["compat"]:
            headline(img, ["Why XLOOKUP", "is better"], T["why"], t, y=250, size=76, accent=(255, 210, 80))
            items = [(T["b1"], "No counting column numbers"), (T["b2"], "Looks left or right"),
                     (T["b3"], "Exact match by default"), (T["b4"], "Inserting columns won't break it")]
            for i, (ti, txt) in enumerate(items):
                if t >= ti - 0.1:
                    a = ease(p(t, ti - 0.1, 0.35))
                    y = 560 + i * 170
                    x = 90 + (1 - a) * 80
                    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                    cd = ImageDraw.Draw(card)
                    cd.rounded_rectangle([x, y, x + 900, y + 130], 26, fill=(255, 255, 255, int(240 * a)))
                    cd.ellipse([x + 30, y + 30, x + 100, y + 100], fill=XL + (int(255 * a),))
                    cd.text((x + 65, y + 66), "✓", font=I(44, "Black"), fill=(255, 255, 255, int(255 * a)), anchor="mm")
                    cd.text((x + 130, y + 65), txt, font=M(42, 800), fill=INK + (int(255 * a),), anchor="lm")
                    img.alpha_composite(card)

        # compatibility
        if T["compat"] <= t < T["cta"]:
            a = ease(p(t, T["compat"], 0.4))
            headline(img, ["Works in"], T["compat"], t, y=520, size=70)
            for i, s_ in enumerate(["Excel for Microsoft 365", "Excel 2021 or later"]):
                y = 680 + i * 150
                d.rounded_rectangle([140, y + (1 - a) * 30, 940, y + 120 + (1 - a) * 30], 60, fill=mix(DEEP, XL, a), outline=mix(DEEP, WHITE, a), width=3)
                d.text((W // 2, y + 60 + (1 - a) * 30), s_, font=M(46, 800), fill=mix(DEEP, WHITE, a), anchor="mm")

        # call to action
        if T["cta"] <= t < T["close"]:
            a = ease(p(t, T["cta"], 0.4))
            bx, by = W // 2, 640
            d.rounded_rectangle([bx - 70, by - 90, bx + 70, by + 90], 14, fill=mix(DEEP, WHITE, a))
            d.polygon([(bx - 70, by + 90), (bx, by + 40), (bx + 70, by + 90)], fill=DEEP)
            headline(img, ["Save this tip", "for your next report"], T["cta"] + 0.2, t, y=860, size=66, accent=(255, 210, 80))
            b = ease(p(t, T["cta"] + 1.8, 0.4))
            if b > 0.01: d.text((W // 2, 1100), "Follow " + BRAND.title().replace("365 Office Hacks", "365 Office Hacks"), font=M(52, 800), fill=mix(DEEP, WHITE, b), anchor="mm")
            if b > 0.01: d.text((W // 2, 1170), "for a new Excel tip every day", font=M(40, 700), fill=mix(DEEP, (200, 230, 220), b), anchor="mm")

        # closing brand card
        if t >= T["close"]:
            a = ease(p(t, T["close"], 0.5))
            d.rectangle([0, 0, W, H], fill=mix(img.getpixel((5, 5))[:3], DEEP, a))
            d.rounded_rectangle([W // 2 - 90, 560 - (1 - a) * 40, W // 2 + 90, 740 - (1 - a) * 40], 34, fill=mix(DEEP, XL, a))
            d.text((W // 2, 650 - (1 - a) * 40), "365", font=M(78, 900), fill=mix(DEEP, WHITE, a), anchor="mm")
            d.text((W // 2, 850), BRAND, font=M(74, 900), fill=mix(DEEP, WHITE, a), anchor="mm")
            d.text((W // 2, 950), TAG, font=M(40, 700), fill=mix(DEEP, (255, 210, 80), a), anchor="mm")
            b = ease(p(t, T["close"] + 0.8, 0.5))
            for i, s_ in enumerate(wrap(d, "Follow for more Excel and Microsoft 365 tips", I(38, "SemiBold"), 820)):
                d.text((W // 2, 1080 + i * 52), s_, font=I(38, "SemiBold"), fill=mix(DEEP, LIGHT, b), anchor="mm")
        else:
            brand_mark(img)
        if t < T["close"]:
            draw_caption(img, groups, t)
        ff.stdin.write(img.convert("RGB").tobytes())
    ff.stdin.close(); ff.wait()
    print(out)


if __name__ == "__main__":
    a = sys.argv[1:]
    prev = float(a[a.index("--preview") + 1]) if "--preview" in a else None
    render(a[0], a[1], a[2], prev)
