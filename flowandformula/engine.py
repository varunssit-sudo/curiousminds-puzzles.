from PIL import Image, ImageDraw, ImageFont
import math

W, H, FPS = 1080, 1920, 30
import os
FD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts") + "/"
_fc = {}
def F(size, w="Bold"):
    k = (size, w)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(FD + f"Inter-{w}.otf", size)
    return _fc[k]
def MONO(size):
    k = (size, "mono")
    if k not in _fc:
        _fc[k] = ImageFont.truetype(FD + "DejaVuSansMono-Bold.ttf", size)
    return _fc[k]

BG = (15, 23, 42)
BG2 = (30, 41, 59)
GREEN = (33, 163, 102)
XLGREEN = (16, 124, 65)
YELLOW = (250, 204, 21)
RED = (239, 68, 68)
BLUE = (59, 130, 246)
WHITE = (255, 255, 255)
INK = (17, 24, 39)
GRID = (218, 220, 224)
HEAD = (243, 244, 246)

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x):
    x = clamp(x); return 1 - (1 - x) ** 3
def prog(t, a, d): return clamp((t - a) / d)
def mix(c1, c2, a): return tuple(int(c1[i] + (c2[i] - c1[i]) * a) for i in range(3))

def background():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    for y in range(0, H, 8):
        a = y / H
        d.rectangle([0, y, W, y + 8], fill=mix((12, 20, 38), (22, 33, 56), a))
    return img

def brand(d, series):
    d.ellipse([60, 238, 84, 262], fill=GREEN)
    d.text((98, 250), "FLOW & FORMULA", font=F(30, "ExtraBold"), fill=WHITE, anchor="lm")
    tw = d.textlength(series, font=F(26, "Bold"))
    d.rounded_rectangle([W - 60 - tw - 36, 228, W - 60, 272], 22, fill=BG2, outline=GREEN, width=2)
    d.text((W - 60 - tw / 2 - 18, 250), series, font=F(26, "Bold"), fill=(167, 243, 208), anchor="mm")

def hook(d, segs, y=300, size=74, maxw=960):
    # segs: list of (text, color); wrap word by word, centered
    f = F(size, "Black")
    words = []
    for txt, col in segs:
        for w in txt.split():
            words.append((w, col))
    lines, cur, cw = [], [], 0
    sp = d.textlength(" ", font=f)
    for w, c in words:
        wl = d.textlength(w, font=f)
        if cur and cw + sp + wl > maxw:
            lines.append((cur, cw)); cur, cw = [], 0
        cw = cw + (sp if cur else 0) + wl
        cur.append((w, c, wl))
    if cur: lines.append((cur, cw))
    for i, (ln, lw) in enumerate(lines):
        x = (W - lw) / 2
        for w, c, wl in ln:
            d.text((x, y + i * (size + 12)), w, font=f, fill=c)
            x += wl + sp
    return y + len(lines) * (size + 12)

def step_pill(img, text, t0, t, y=560):
    a = ease(prog(t, t0, 0.3))
    if a <= 0: return
    f = F(44, "ExtraBold")
    d = ImageDraw.Draw(img)
    tw = d.textlength(text, font=f)
    w = tw + 80
    x0 = (W - w) / 2
    dy = int((1 - a) * 30)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle([x0, y + dy, x0 + w, y + 84 + dy], 42, fill=YELLOW + (int(255 * a),))
    ld.text((W / 2, y + 42 + dy), text, font=f, fill=INK + (int(255 * a),), anchor="mm")
    img.paste(Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB"))

def keycaps(img, keys, t0, t1, t, y=1270):
    if not (t0 <= t <= t1): return
    d = ImageDraw.Draw(img)
    f = F(58, "ExtraBold"); fp = F(50, "Black")
    widths = [max(130, d.textlength(k, font=f) + 70) for k in keys]
    gap = 70
    total = sum(widths) + gap * (len(keys) - 1)
    x = (W - total) / 2
    # backing
    d.rounded_rectangle([x - 40, y - 40, x + total + 40, y + 160], 36, fill=(15, 23, 42))
    for i, (k, w) in enumerate(zip(widths and keys, widths)):
        kt = t0 + i * 0.35
        a = prog(t, kt, 0.25)
        if a <= 0:
            d.rounded_rectangle([x, y + 8, x + w, y + 128], 22, outline=(71, 85, 105), width=3)
        else:
            bounce = int(math.sin(a * math.pi) * 14)
            d.rounded_rectangle([x, y + 18, x + w, y + 138], 22, fill=(148, 163, 184))
            d.rounded_rectangle([x, y + bounce, x + w, y + 120 + bounce], 22, fill=WHITE)
            d.text((x + w / 2, y + 60 + bounce), k, font=f, fill=INK, anchor="mm")
        if i < len(keys) - 1:
            d.text((x + w + gap / 2, y + 62), "+", font=fp, fill=YELLOW, anchor="mm")
        x += w + gap

def formula_bar(d, y, ref, text, hl=None, x0=60, x1=1020):
    d.rounded_rectangle([x0, y, x1, y + 78], 14, fill=WHITE)
    d.rectangle([x0 + 10, y + 12, x0 + 130, y + 66], fill=HEAD)
    d.text((x0 + 70, y + 39), ref, font=F(30, "SemiBold"), fill=INK, anchor="mm")
    d.text((x0 + 165, y + 39), "fx", font=F(32, "Bold"), fill=(107, 114, 128), anchor="mm")
    d.line([x0 + 195, y + 14, x0 + 195, y + 64], fill=GRID, width=2)
    f = MONO(32)
    x = x0 + 215
    for i, ch in enumerate(text):
        col = INK
        if hl:
            for (a, b, c) in hl:
                if a <= i < b: col = c
        d.text((x, y + 39), ch, font=f, fill=col, anchor="lm")
        x += d.textlength(ch, font=f)
    return x

class Sheet:
    def __init__(self, x, y, colw, rowh, letters, font=34, rnw=64):
        self.x, self.y, self.colw, self.rowh, self.letters, self.fs, self.rnw = x, y, colw, rowh, letters, font, rnw
    def cx(self, c): return self.x + self.rnw + sum(self.colw[:c])
    def cy(self, r): return self.y + self.rowh * (r + 1)  # r=0 is first data row (Excel row 1)
    def rect(self, r, c, r2=None, c2=None):
        r2 = r if r2 is None else r2; c2 = c if c2 is None else c2
        return [self.cx(c), self.cy(r), self.cx(c2) + self.colw[c2], self.cy(r2) + self.rowh]
    def draw(self, img, rows, styles=None, nrows=None):
        styles = styles or {}
        d = ImageDraw.Draw(img)
        n = nrows if nrows is not None else len(rows)
        tw = self.rnw + sum(self.colw)
        th = self.rowh * (n + 1)
        d.rounded_rectangle([self.x - 6, self.y - 6, self.x + tw + 6, self.y + th + 6], 16, fill=WHITE)
        # header letters
        d.rectangle([self.x, self.y, self.x + tw, self.y + self.rowh], fill=HEAD)
        d.rectangle([self.x, self.y, self.x + self.rnw, self.y + th], fill=HEAD)
        for c, L in enumerate(self.letters):
            d.text((self.cx(c) + self.colw[c] / 2, self.y + self.rowh / 2), L, font=F(28, "SemiBold"), fill=(75, 85, 99), anchor="mm")
        for r in range(n):
            d.text((self.x + self.rnw / 2, self.cy(r) + self.rowh / 2), str(r + 1), font=F(26, "SemiBold"), fill=(75, 85, 99), anchor="mm")
        # cells
        for r in range(n):
            row = rows[r] if r < len(rows) else []
            for c in range(len(self.colw)):
                st = styles.get((r, c), {})
                rc = self.rect(r, c)
                if "bg" in st:
                    d.rectangle(rc, fill=st["bg"])
                val = row[c] if c < len(row) else ""
                if val:
                    bold = st.get("bold", r == 0)
                    f = F(self.fs, "Bold" if bold else "Medium")
                    col = st.get("fg", INK)
                    if st.get("right"):
                        d.text((rc[2] - 14, (rc[1] + rc[3]) / 2), val, font=f, fill=col, anchor="rm")
                    else:
                        d.text((rc[0] + 14, (rc[1] + rc[3]) / 2), val, font=f, fill=col, anchor="lm")
        # gridlines
        for r in range(n + 2):
            yy = self.y + self.rowh * r
            d.line([self.x, yy, self.x + tw, yy], fill=GRID, width=2)
        xx = self.x
        d.line([xx, self.y, xx, self.y + th], fill=GRID, width=2)
        xx += self.rnw
        for w in self.colw + [0]:
            d.line([xx, self.y, xx, self.y + th], fill=GRID, width=2)
            xx += w
    def box(self, img, rc, color, width=6):
        d = ImageDraw.Draw(img)
        d.rectangle([rc[0] - 2, rc[1] - 2, rc[2] + 2, rc[3] + 2], outline=color, width=width)

def cursor(d, x, y, click=0.0):
    if click > 0:
        r = 20 + 40 * click
        d.ellipse([x - r, y - r, x + r, y + r], outline=YELLOW, width=5)
    pts = [(x, y), (x, y + 56), (x + 14, y + 43), (x + 25, y + 66), (x + 35, y + 61), (x + 24, y + 39), (x + 42, y + 39)]
    d.polygon(pts, fill=WHITE, outline=INK)
    d.line(pts + [pts[0]], fill=INK, width=3)

def check(d, x, y, s=40, color=GREEN):
    d.ellipse([x, y, x + s, y + s], fill=color)
    d.line([(x + s * .25, y + s * .52), (x + s * .43, y + s * .70), (x + s * .76, y + s * .32)], fill=WHITE, width=max(4, s // 9))

def end_card(title, sub):
    img = background()
    d = ImageDraw.Draw(img)
    cx = W // 2
    d.rounded_rectangle([cx - 120, 470, cx + 120, 710], 52, fill=XLGREEN)
    d.text((cx, 590), "fx", font=F(130, "Black"), fill=WHITE, anchor="mm")
    d.text((cx, 800), "Flow & Formula", font=F(76, "Black"), fill=WHITE, anchor="mm")
    d.text((cx, 870), "Excel, Word, PowerPoint, Outlook + Power Automate", font=F(34, "SemiBold"), fill=(148, 163, 184), anchor="mm")
    d.text((cx, 1010), title, font=F(64, "ExtraBold"), fill=WHITE, anchor="mm")
    # save pill with bookmark
    f = F(66, "Black")
    tw = d.textlength("Save this", font=f)
    w = tw + 170
    x0 = cx - w / 2
    d.rounded_rectangle([x0, 1090, x0 + w, 1210], 60, fill=YELLOW)
    bx, by = x0 + 50, 1118
    d.polygon([(bx, by), (bx + 46, by), (bx + 46, by + 64), (bx + 23, by + 46), (bx, by + 64)], fill=INK)
    d.text((x0 + 120 + tw / 2, 1150), "Save this", font=f, fill=INK, anchor="mm")
    d.text((cx, 1300), sub, font=F(40, "SemiBold"), fill=(167, 243, 208), anchor="mm")
    d.text((cx, 1380), "Follow @flowandformula", font=F(44, "Bold"), fill=WHITE, anchor="mm")
    return img

def progress(d, t, total):
    d.rectangle([0, H - 10, int(W * t / total), H], fill=GREEN)

def typed(s, t, a, b):
    n = int(len(s) * prog(t, a, b - a) + 1e-6)
    return s[:n]
