"""Numbers in Motion: bar-chart-race reel renderer (1080x1920, 30 fps).
Input: a CSV with columns year,name,value (one row per name per year) plus the post's hook, title,
source and unit. Output: <id>.mp4 (silent track; music is added in Instagram)."""
import csv, math, os, subprocess, sys, zlib
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
FD = os.path.join(HERE, "..", "flowandformula", "fonts") + "/"
_fc = {}
def F(size, w="Bold"):
    if (size, w) not in _fc:
        _fc[(size, w)] = ImageFont.truetype(FD + f"Inter-{w}.otf", size)
    return _fc[(size, w)]

BG1, BG2 = (10, 14, 30), (24, 22, 56)
ACCENT = (56, 189, 248)
YEL = (250, 204, 21)
WHITE = (255, 255, 255)
MUTED = (148, 163, 184)
PALETTE = [(56, 189, 248), (244, 114, 182), (250, 204, 21), (52, 211, 153), (167, 139, 250), (251, 146, 60),
           (248, 113, 113), (45, 212, 191), (163, 230, 53), (96, 165, 250), (232, 121, 249), (253, 186, 116)]
TOPN = 10
RACE_S, HOLD_S, END_S = 24.0, 3.0, 3.0

def color(name):
    return PALETTE[zlib.crc32(name.encode()) % len(PALETTE)]

def fmt(v, unit):
    pre = "$" if unit in ("usd", "usd_pc") else ""
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(v) >= div:
            x = v / div
            return f"{pre}{x:.2f}{suf}" if x < 10 else f"{pre}{x:.1f}{suf}" if x < 100 else f"{pre}{x:.0f}{suf}"
    return f"{pre}{v:,.0f}"

def load(path):
    data = {}
    for r in csv.DictReader(open(path)):
        if r["value"] in ("", None):
            continue
        data.setdefault(r["name"], {})[int(r["year"])] = float(r["value"])
    years = sorted({y for d in data.values() for y in d})
    # fill gaps inside each series by straight-line interpolation (no invented values outside the data range)
    for n, d in data.items():
        ys = sorted(d)
        for a, b in zip(ys, ys[1:]):
            for y in range(a + 1, b):
                d[y] = d[a] + (d[b] - d[a]) * (y - a) / (b - a)
    return data, years

def value_at(d, yf):
    y0 = math.floor(yf); fr = yf - y0
    if y0 not in d:
        return None
    if fr == 0 or (y0 + 1) not in d:
        return d[y0]
    return d[y0] + (d[y0 + 1] - d[y0]) * fr

def background():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(0, H, 6):
        a = y / H
        d.rectangle([0, y, W, y + 6], fill=tuple(int(BG1[i] + (BG2[i] - BG1[i]) * a) for i in range(3)))
    return img

def clean(text):
    """Drop emoji and other characters the fonts cannot draw."""
    return "".join(ch for ch in text if ord(ch) < 0x2000).strip()

def wrap(d, text, f, maxw):
    text = clean(text)
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) > maxw and cur:
            lines.append(cur); cur = w
        else:
            cur = t
    if cur: lines.append(cur)
    return lines

def header(d, hook, title):
    d.ellipse([60, 238, 84, 262], fill=ACCENT)
    d.text((98, 250), "NUMBERS IN MOTION", font=F(30, "ExtraBold"), fill=WHITE, anchor="lm")
    y = 300
    for ln in wrap(d, hook, F(66, "Black"), 960):
        d.text((W / 2, y), ln, font=F(66, "Black"), fill=YEL, anchor="ma"); y += 78
    for ln in wrap(d, title, F(38, "SemiBold"), 960):
        d.text((W / 2, y + 6), ln, font=F(38, "SemiBold"), fill=MUTED, anchor="ma"); y += 48
    return y

class Race:
    def __init__(self, csv_path, hook, title, source, unit):
        self.data, self.years = load(csv_path)
        self.hook, self.title, self.source, self.unit = hook, title, source, unit
        self.pos = {}                      # smoothed bar positions, carried frame to frame
        self.total = RACE_S + HOLD_S + END_S

    def frame(self, t):
        y0, y1 = self.years[0], self.years[-1]
        yf = y0 + (y1 - y0) * min(1.0, t / RACE_S)
        img = background(); d = ImageDraw.Draw(img)
        top = header(d, self.hook, self.title) + 30
        vals = [(n, value_at(dd, yf)) for n, dd in self.data.items()]
        vals = sorted([v for v in vals if v[1] is not None and v[1] > 0], key=lambda x: -x[1])[:TOPN + 1]
        area_top, area_bot = max(top, 620), 1430
        slot = (area_bot - area_top) / TOPN
        bar_h = slot * 0.74
        vmax = vals[0][1] if vals else 1
        x0, xmax = 70, 860
        seen = set()
        for rank, (n, v) in enumerate(vals):
            target = rank
            cur = self.pos.get(n, TOPN + 0.5)
            cur += (target - cur) * 0.18
            self.pos[n] = cur; seen.add(n)
        for n in list(self.pos):
            if n not in seen:
                self.pos[n] += (TOPN + 1 - self.pos[n]) * 0.18
        order = sorted(vals, key=lambda x: -self.pos[x[0]])          # draw lower bars first
        for n, v in order:
            p = self.pos[n]
            if p > TOPN - 0.05:
                continue
            y = area_top + p * slot
            w = max(6, (xmax - x0) * v / vmax)
            c = color(n)
            d.rounded_rectangle([x0, y, x0 + w, y + bar_h], 12, fill=c)
            f = F(34, "ExtraBold")
            label = n if d.textlength(n, font=f) < w - 30 else None
            if label:
                d.text((x0 + 18, y + bar_h / 2), n, font=f, fill=(10, 14, 30), anchor="lm")
                d.text((x0 + w + 14, y + bar_h / 2), fmt(v, self.unit), font=F(32, "Bold"), fill=WHITE, anchor="lm")
            else:
                d.text((x0 + w + 14, y + bar_h / 2 - 17), n, font=F(30, "ExtraBold"), fill=WHITE, anchor="lm")
                d.text((x0 + w + 14, y + bar_h / 2 + 19), fmt(v, self.unit), font=F(28, "SemiBold"), fill=MUTED, anchor="lm")
        d.text((1010, 1420), str(int(round(yf)) if t >= RACE_S else int(yf)), font=F(150, "Black"), fill=(255, 255, 255), anchor="rs")
        d.text((W / 2, 1490), f"Source: {self.source}", font=F(28, "SemiBold"), fill=MUTED, anchor="mm")
        d.rectangle([0, H - 10, int(W * min(1, t / self.total)), H], fill=ACCENT)
        if t > RACE_S + HOLD_S:
            a = min(1.0, (t - RACE_S - HOLD_S) / 0.4)
            img = Image.blend(img, self.end_card(vals), a)
        return img

    def end_card(self, vals):
        img = background(); d = ImageDraw.Draw(img)
        d.text((W / 2, 560), "And the winner is...", font=F(52, "Bold"), fill=MUTED, anchor="mm")
        if vals:
            d.text((W / 2, 680), vals[0][0], font=F(96, "Black"), fill=YEL, anchor="mm")
            d.text((W / 2, 790), fmt(vals[0][1], self.unit) + f" in {self.years[-1]}", font=F(48, "Bold"), fill=WHITE, anchor="mm")
        d.rounded_rectangle([140, 930, 940, 1080], 75, fill=ACCENT)
        d.text((W / 2, 1005), "Which should we race next?", font=F(50, "Black"), fill=(10, 14, 30), anchor="mm")
        d.text((W / 2, 1150), "Comment below and follow", font=F(42, "SemiBold"), fill=WHITE, anchor="mm")
        d.text((W / 2, 1220), "@numbersinmotion", font=F(54, "Black"), fill=WHITE, anchor="mm")
        d.text((W / 2, 1320), f"Source: {self.source}", font=F(28, "SemiBold"), fill=MUTED, anchor="mm")
        return img

def render(post, csv_path, out_dir):
    r = Race(csv_path, post["hook"], post["title"], post["source"], post.get("unit", "count"))
    os.makedirs(out_dir, exist_ok=True)
    tmp, final = os.path.join(out_dir, post["id"] + ".tmp.mp4"), os.path.join(out_dir, post["id"] + ".mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest",
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                          "-movflags", "+faststart", tmp], stdin=subprocess.PIPE)
    for i in range(int(r.total * FPS)):
        p.stdin.write(r.frame(i / FPS).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg failed for " + post["id"])
    os.replace(tmp, final)
    return final

if __name__ == "__main__":
    # python race.py <csv> <hook> <title> <source> <unit> <out.mp4 | still:SECONDS>
    csvp, hook, title, source, unit, out = sys.argv[1:7]
    post = {"id": "test", "hook": hook, "title": title, "source": source, "unit": unit}
    if out.startswith("still:"):
        r = Race(csvp, hook, title, source, unit); ts = float(out[6:])
        for i in range(int(ts * FPS) + 1):
            img = r.frame(i / FPS)
        img.save("still.png")
    else:
        print(render(post, csvp, os.path.dirname(out) or "."))
