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

svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="1000" viewBox="0 0 1000 1000">
<defs>
<radialGradient id="bg" cx="50%" cy="40%" r="65%"><stop offset="0" stop-color="#1B2A5C"/><stop offset="1" stop-color="#0B1330"/></radialGradient>
<linearGradient id="br" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#8A5CFF"/><stop offset="0.5" stop-color="#5E8CF0"/><stop offset="1" stop-color="#1FD1C1"/></linearGradient>
<clipPath id="clip"><path d="{brain}"/></clipPath>
</defs>
<rect width="1000" height="1000" fill="url(#bg)"/>
<path d="{brain}" fill="url(#br)"/>
<g clip-path="url(#clip)">
<path d="{cuts}" fill="none" stroke="{NAVY}" stroke-width="10" stroke-linejoin="round"/>
<path d="M 500 80 C 480 150 515 200 500 250 M 500 770 C 485 820 510 870 500 920" fill="none" stroke="{NAVY}" stroke-width="22" stroke-linecap="round"/>
</g>
<g fill="none" stroke-linecap="round" stroke-linejoin="round">
<path d="M 405 400 A 98 98 0 1 1 548 488 Q 500 518 500 556 L 500 560" stroke="{NAVY}" stroke-width="118"/>
<path d="M 405 400 A 98 98 0 1 1 548 488 Q 500 518 500 556 L 500 560" stroke="#FFFFFF" stroke-width="80"/>
</g>
<g transform="translate(500 702) rotate(-10)">
<g fill="{NAVY}" transform="scale(1.22)"><rect x="-42" y="-42" width="84" height="84" rx="10"/><circle cx="0" cy="-49" r="20"/><circle cx="49" cy="0" r="20"/></g>
<g fill="#FFB627"><rect x="-42" y="-42" width="84" height="84" rx="10"/><circle cx="0" cy="-49" r="20"/><circle cx="49" cy="0" r="20"/></g>
</g>
</svg>'''
open("profile.svg", "w").write(svg)
