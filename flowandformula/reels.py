import sys, subprocess, os
from engine import *

def steps(img, t, lst):
    cur = [s for s in lst if t >= s[0]]
    if cur: step_pill(img, cur[-1][1], cur[-1][0], t)

# ---------------- Reel 1: Flash Fill ----------------
NAMES = ["Aisha Khan", "Rahul Mehta", "Sara Ali", "John Smith", "Fatima Noor", "Arjun Rao", "Maria Lopez", "Omar Hassan"]
R1_TOTAL, R1_END = 16.0, 13.0
def reel1(t):
    img = background(); d = ImageDraw.Draw(img)
    brand(d, "SHORTCUT MONDAY")
    hook(d, [("Stop splitting names", WHITE)]); hook(d, [("by hand", RED)], y=386)
    sh = Sheet(60, 790, [380, 258, 258], 64, ["A", "B", "C"], font=32, rnw=64)
    rows = [["Full Name", "First Name", "Last Name"]] + [[n, "", ""] for n in NAMES]
    styles = {(0, 0): {"bg": (220, 252, 231)}, (0, 1): {"bg": (220, 252, 231)}, (0, 2): {"bg": (220, 252, 231)}}
    active, ref, ftxt = None, "B2", ""
    # first names
    rows[1][1] = typed("Aisha", t, 3.0, 4.4)
    if t >= 2.5: active, ftxt = (1, 1), rows[1][1]
    for i in range(1, 8):
        ti = 7.3 + i * 0.09
        if t >= ti:
            rows[i + 1][1] = NAMES[i].split()[0]
            a = 1 - prog(t, ti, 1.2)
            styles[(i + 1, 1)] = {"bg": mix(WHITE, (187, 247, 208), a), "fg": mix(INK, XLGREEN, a)}
    # last names
    if t >= 10.0:
        active, ref = (1, 2), "C2"
        rows[1][2] = typed("Khan", t, 10.2, 11.0); ftxt = rows[1][2]
    for i in range(1, 8):
        ti = 11.9 + i * 0.09
        if t >= ti:
            rows[i + 1][2] = NAMES[i].split()[1]
            a = 1 - prog(t, ti, 1.2)
            styles[(i + 1, 2)] = {"bg": mix(WHITE, (187, 247, 208), a), "fg": mix(INK, XLGREEN, a)}
    formula_bar(d, 680, ref if active else "A1", ftxt if active else "Full Name")
    sh.draw(img, rows, styles)
    if active:
        if 7.3 <= t < 10.0:
            sh.box(img, sh.rect(1, 1, 8, 1), XLGREEN, 5)
        elif t >= 11.9:
            sh.box(img, sh.rect(1, 2, 8, 2), XLGREEN, 5)
        else:
            sh.box(img, sh.rect(*active), XLGREEN, 6)
    steps(img, t, [(2.5, "Type the first one..."), (6.0, "Now press Ctrl + E"), (9.9, "Works for last names too")])
    keycaps(img, ["Ctrl", "E"], 6.4, 9.6, t)
    keycaps(img, ["Ctrl", "E"], 11.2, 12.9, t)
    return img

# ---------------- Reel 2: XLOOKUP ----------------
DATA2 = [("Al Noor Trading", "Office", "12,400"), ("Gulf Steel", "Metals", "45,200"), ("Desert Logistics", "Freight", "31,750"),
         ("Emirates Packaging", "Packaging", "8,900"), ("Blue Wave IT", "IT", "27,300"), ("Falcon Fuels", "Fuel", "52,100"),
         ("Oasis Catering", "Food", "6,450")]
R2_TOTAL, R2_END = 18.0, 15.0
def reel2(t):
    img = background(); d = ImageDraw.Draw(img)
    brand(d, "FORMULA FIX")
    hook(d, [("Still using", WHITE), ("VLOOKUP?", YELLOW)])
    deleted = t >= 5.8
    if not deleted:
        sh = Sheet(60, 790, [360, 250, 230], 60, ["A", "B", "C"], font=31)
        rows = [["Supplier", "Category", "Spend ($)"]] + [list(r) for r in DATA2] + [["", "", ""], ["Gulf Steel", "", "45,200"]]
        styles = {(0, c): {"bg": (220, 252, 231)} for c in range(3)}
        for r in range(1, 8): styles[(r, 2)] = {"right": True}
        styles[(9, 0)] = {"bg": (254, 249, 195), "bold": True}
        styles[(9, 2)] = {"right": True, "bold": True}
        if 5.0 <= t < 5.8:
            a = 0.5 + 0.5 * math.sin((t - 5.0) * 14)
            for r in range(0, 10): styles[(r, 1)] = dict(styles.get((r, 1), {}), bg=mix(WHITE, (254, 202, 202), a))
        f = "=VLOOKUP(A10,A2:C8,3,FALSE)"
        hl = [(19, 20, RED)] if t >= 2.5 else None
        formula_bar(d, 680, "C10", f, hl)
        sh.draw(img, rows, styles)
        sh.box(img, sh.rect(9, 2), XLGREEN, 6)
        # column counting badges
        for i in range(3):
            if t >= 2.9 + i * 0.45 and t < 5.0:
                x = sh.cx(i) + sh.colw[i] / 2; y = sh.y + sh.rowh / 2
                d.ellipse([x - 28, y - 28, x + 28, y + 28], fill=RED)
                d.text((x, y), str(i + 1), font=F(34, "Black"), fill=WHITE, anchor="mm")
    else:
        sh = Sheet(60, 790, [380, 260], 60, ["A", "B"], font=31)
        rows = [["Supplier", "Spend ($)"]] + [[r[0], r[2]] for r in DATA2] + [["", ""], ["Gulf Steel", ""]]
        styles = {(0, c): {"bg": (220, 252, 231)} for c in range(2)}
        for r in range(1, 8): styles[(r, 1)] = {"right": True}
        styles[(9, 0)] = {"bg": (254, 249, 195), "bold": True}
        if t < 7.5:
            rows[9][1] = "#REF!"
            styles[(9, 1)] = {"fg": RED, "bold": True, "bg": (254, 226, 226)}
            formula_bar(d, 680, "B10", "=VLOOKUP(A10,A2:B8,3,FALSE)", [(19, 20, RED)])
        else:
            f = "=XLOOKUP(A10,A2:A8,B2:B8)"
            ft = typed(f, t, 7.9, 10.0)
            hl = [(9, 12, (202, 138, 4)), (13, 18, BLUE), (19, 24, XLGREEN)]
            formula_bar(d, 680, "B10", ft, hl)
            if t >= 10.3:
                rows[9][1] = "45,200"
                a = 1 - prog(t, 10.3, 1.5)
                styles[(9, 1)] = {"right": True, "bold": True, "fg": mix(INK, XLGREEN, a), "bg": mix(WHITE, (187, 247, 208), a)}
        sh.draw(img, rows, styles)
        if t >= 7.5:
            n = len(typed(f, t, 7.9, 10.0))
            if n >= 12: sh.box(img, sh.rect(9, 0), (202, 138, 4), 5)
            if n >= 18: sh.box(img, sh.rect(1, 0, 7, 0), BLUE, 5)
            if n >= 24: sh.box(img, sh.rect(1, 1, 7, 1), XLGREEN, 5)
        else:
            sh.box(img, sh.rect(9, 1), RED, 6)
    steps(img, t, [(2.5, "VLOOKUP makes you count columns"), (5.0, "Delete one column... it breaks"), (7.5, "XLOOKUP: find, where, return")])
    if t >= 11.8:
        a = ease(prog(t, 11.8, 0.4))
        y = 880 + int((1 - a) * 40)
        d.rounded_rectangle([110, y, 970, y + 210], 30, fill=BG2, outline=GREEN, width=3)
        check(d, 150, y + 30, 56)
        d.text((230, y + 58), "Exact match by default", font=F(46, "ExtraBold"), fill=WHITE, anchor="lm")
        if t >= 12.6:
            check(d, 150, y + 120, 56)
            d.text((230, y + 148), "Looks left or right", font=F(46, "ExtraBold"), fill=WHITE, anchor="lm")
    return img

# ---------------- Reel 3: Remove Duplicates ----------------
DATA3 = [("Al Noor Trading", "Dubai", 0), ("Gulf Steel", "Sharjah", 0), ("Desert Logistics", "Abu Dhabi", 0), ("Gulf Steel", "Sharjah", 1),
         ("Blue Wave IT", "Dubai", 0), ("Falcon Fuels", "Ajman", 0), ("Al Noor Trading", "Dubai", 1), ("Oasis Catering", "Dubai", 0),
         ("Blue Wave IT", "Dubai", 1), ("Emirates Packaging", "Sharjah", 0), ("Falcon Fuels", "Ajman", 1), ("Sky Print Co", "Dubai", 0)]
R3_TOTAL, R3_END = 16.5, 13.5
def ribbon(d, y, data_on, rd_hl):
    d.rounded_rectangle([60, y, 1020, y + 128], 14, fill=WHITE)
    d.rectangle([60, y + 14, 1020, y + 60], fill=XLGREEN)
    tabs = ["Home", "Insert", "Formulas", "Data", "Review"]
    x = 90; pos = {}
    for tb in tabs:
        f = F(28, "SemiBold"); tw = d.textlength(tb, font=f)
        if tb == "Data" and data_on:
            d.rectangle([x - 14, y + 14, x + tw + 14, y + 60], fill=WHITE)
            d.text((x, y + 37), tb, font=f, fill=XLGREEN, anchor="lm")
        else:
            d.text((x, y + 37), tb, font=f, fill=WHITE, anchor="lm")
        pos[tb] = (x + tw / 2, y + 37); x += tw + 52
    btns = ["Sort", "Filter", "Text to Columns", "Remove Duplicates"] if data_on else ["Paste", "Bold", "Wrap Text", "Merge"]
    x = 80
    for b in btns:
        f = F(25, "SemiBold"); tw = d.textlength(b, font=f)
        if data_on and b == "Remove Duplicates" and rd_hl:
            d.rounded_rectangle([x - 10, y + 70, x + tw + 10, y + 118], 8, fill=(220, 252, 231), outline=XLGREEN, width=3)
        d.text((x, y + 94), b, font=f, fill=INK, anchor="lm")
        pos[b] = (x + tw / 2, y + 94); x += tw + 42
    return pos

def reel3(t):
    img = background(); d = ImageDraw.Draw(img)
    brand(d, "1-CLICK CLEAN")
    hook(d, [("Your list has", WHITE), ("duplicates", RED)])
    removed = t >= 11.5
    pos = ribbon(d, 660, t >= 5.4, t >= 6.4)
    data = [r for r in DATA3 if not (removed and r[2])]
    rows = [["Supplier", "City"]] + [[a, b] for a, b, _ in data]
    sh = Sheet(60, 810, [520, 376], 47, ["A", "B"], font=28, rnw=64)
    styles = {(0, c): {"bg": (220, 252, 231)} for c in range(2)}
    if not removed:
        pulse = 0.6 + 0.4 * math.sin(t * 6)
        for i, r in enumerate(DATA3):
            if r[2] and t >= 0.6:
                for c in range(2): styles[(i + 1, c)] = {"bg": mix(WHITE, (254, 202, 202), pulse), "fg": (185, 28, 28)}
    else:
        a = 1 - prog(t, 11.5, 1.5)
        for i in range(1, len(rows)):
            for c in range(2): styles[(i, c)] = {"bg": mix(WHITE, (187, 247, 208), a)}
    sh.draw(img, rows, styles, nrows=13)
    if 3.4 <= t:
        sh.box(img, sh.rect(0, 0, len(rows) - 1, 1), XLGREEN, 5)
    # cursor path
    cur = None
    if 2.5 <= t < 5.0:
        p = ease(prog(t, 2.5, 0.7))
        tx, ty = sh.cx(0) + 200, sh.cy(2) + 20
        cur = (900 + (tx - 900) * p, 1500 + (ty - 1500) * p, prog(t, 3.2, 0.4) * (t < 3.6))
    elif 5.0 <= t < 6.2:
        p = ease(prog(t, 5.0, 0.4))
        sx, sy = sh.cx(0) + 200, sh.cy(2) + 20; tx, ty = pos["Data"]
        cur = (sx + (tx - sx) * p, sy + (ty - sy) * p, prog(t, 5.3, 0.4) * (t < 5.7))
    elif 6.2 <= t < 9.0:
        p = ease(prog(t, 6.2, 0.4))
        sx, sy = pos["Data"]; tx, ty = pos["Remove Duplicates"]
        cur = (sx + (tx - sx) * p, sy + (ty - sy) * p, prog(t, 6.5, 0.4) * (t < 6.9))
    if cur: cursor(d, cur[0], cur[1], cur[2])
    keycaps(img, ["Alt", "A", "M"], 7.0, 8.9, t)
    if 9.0 <= t < 11.5:
        a = ease(prog(t, 9.0, 0.25))
        y = 1010 + int((1 - a) * 30)
        d.rounded_rectangle([100, y, 980, y + 330], 18, fill=WHITE, outline=(148, 163, 184), width=3)
        d.rectangle([103, y + 3, 977, y + 64], fill=HEAD)
        d.text((130, y + 34), "Microsoft Excel", font=F(30, "SemiBold"), fill=INK, anchor="lm")
        check(d, 140, y + 100, 64)
        d.text((230, y + 112), "4 duplicate values found and", font=F(34, "SemiBold"), fill=INK, anchor="lm")
        d.text((230, y + 158), "removed; 8 unique values remain.", font=F(34, "SemiBold"), fill=INK, anchor="lm")
        d.rounded_rectangle([770, y + 230, 940, y + 300], 10, fill=XLGREEN)
        d.text((855, y + 265), "OK", font=F(32, "Bold"), fill=WHITE, anchor="mm")
    steps(img, t, [(2.5, "Click anywhere in your data"), (5.0, "Data > Remove Duplicates"), (11.5, "Clean list in 5 seconds")])
    return img

REELS = {
    "FF-001": ("FF-001", reel1, R1_TOTAL, R1_END, "Shortcut: Ctrl + E", "Daily Excel shortcuts"),
    "FF-002": ("FF-002", reel2, R2_TOTAL, R2_END, "Switch to XLOOKUP today", "Formula Fix every Wednesday"),
    "FF-003": ("FF-003", reel3, R3_TOTAL, R3_END, "Clean data in 5 seconds", "Shortcut: Alt + A + M"),
}

def frame(key, t):
    name, fn, total, tend, title, sub = REELS[key]
    if t < tend:
        img = fn(t)
    else:
        ec = end_card(title, sub)
        a = prog(t, tend, 0.4)
        img = Image.blend(fn(tend - 0.001), ec, a) if a < 1 else ec
    d = ImageDraw.Draw(img); progress(d, t, total)
    return img

def render(key, out_dir):
    """Render one reel to out_dir/<id>.mp4 (temp name first, renamed only when ffmpeg succeeds)."""
    name, fn, total, *_ = REELS[key]
    os.makedirs(out_dir, exist_ok=True)
    tmp, final = os.path.join(out_dir, f"{name}.tmp.mp4"), os.path.join(out_dir, f"{name}.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest",
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                          "-movflags", "+faststart", tmp], stdin=subprocess.PIPE)
    for i in range(int(total * FPS)):
        p.stdin.write(frame(key, i / FPS).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError(f"ffmpeg failed for {key}")
    os.replace(tmp, final)
    return final

if __name__ == "__main__":
    # python reels.py still FF-001 8.0   |   python reels.py render FF-001 [out_dir]
    mode, key = sys.argv[1], sys.argv[2]
    if mode == "still":
        frame(key, float(sys.argv[3])).save(f"still_{key}_{sys.argv[3]}.png")
    else:
        print(render(key, sys.argv[3] if len(sys.argv) > 3 else "out"))
