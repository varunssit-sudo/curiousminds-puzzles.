import math, sys

cx, cy, rx, ry = 500, 490, 310, 375
NAVY = "#0F1B45"

def pt(t):
    a = math.radians(t)
    k = 1 + 0.09 * math.sin(a)
    return cx + rx * k * math.cos(a), cy + ry * math.sin(a)

def bumps(t0, t1, n):
    pts = [pt(t0 + (t1 - t0) * i / n) for i in range(n + 1)]
    d = f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        r = math.hypot(x1 - x0, y1 - y0) * 0.72
        d += f" A {r:.1f} {r:.1f} 0 0 1 {x1:.1f} {y1:.1f}"
    return d

brain = bumps(274, 626, 13) + " Z"

def edge(p, q, sign):
    (x0, y0), (x1, y1) = p, q
    L = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    def at(u):
        return x0 + ux * u * L, y0 + uy * u * L
    a, b = at(0.40), at(0.60)
    r = 0.14 * L
    sweep = 1 if sign > 0 else 0
    return f" L {a[0]:.1f} {a[1]:.1f} A {r:.1f} {r:.1f} 0 1 {sweep} {b[0]:.1f} {b[1]:.1f} L {x1:.1f} {y1:.1f}"

cell = 165
x0g, y0g, x1g, y1g = 87.5, 50, 912.5, 950
xs = [x0g + cell * i for i in range(int((x1g - x0g) / cell) + 1)]
ys = [y0g + cell * i for i in range(int((y1g - y0g) / cell) + 1)]
cuts = ""
for k, y in enumerate(ys[1:-1], 1):
    cuts += f"M {xs[0]} {y}"
    for i in range(len(xs) - 1):
        cuts += edge((xs[i], y), (xs[i + 1], y), 1 if (i + k) % 2 else -1)
for j, x in enumerate(xs[1:-1], 1):
    cuts += f" M {x} {ys[0]}"
    for i in range(len(ys) - 1):
        cuts += edge((x, ys[i]), (x, ys[i + 1]), 1 if (i + j) % 2 else -1)


# v2 (Varun, 9 Dec 2026): less blue. Four-colour jigsaw brain on white, white seams, like his reference.
PINK, CYAN, ORANGE, GREEN = "#EC1E8C", "#1CA8E6", "#FF9F1C", "#7CC242"
svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="1000" viewBox="0 0 1000 1000">
<defs><clipPath id="clip"><path d="{brain}"/></clipPath></defs>
<rect width="1000" height="1000" fill="#FFFFFF"/>
<g clip-path="url(#clip)">
<rect x="0" y="0" width="500" height="{y0g + cell * 3}" fill="{PINK}"/>
<rect x="500" y="0" width="500" height="{y0g + cell * 3}" fill="{CYAN}"/>
<rect x="0" y="{y0g + cell * 3}" width="500" height="1000" fill="{ORANGE}"/>
<rect x="500" y="{y0g + cell * 3}" width="500" height="1000" fill="{GREEN}"/>
<path d="{cuts}" fill="none" stroke="#FFFFFF" stroke-width="9" stroke-linejoin="round" opacity="0.55"/>
<path d="M 500 0 L 500 1000 M 0 {y0g + cell * 3} L 1000 {y0g + cell * 3}" stroke="#FFFFFF" stroke-width="22"/>
</g>
</svg>'''
open(sys.argv[1] if len(sys.argv) > 1 else "profile.svg", "w").write(svg)
