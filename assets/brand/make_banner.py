import math, base64
W, H = 2560, 1440
NAVY = "#0F1B45"

def edge(p, q, sign):
    (x0, y0), (x1, y1) = p, q
    L = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    at = lambda u: (x0 + ux * u * L, y0 + uy * u * L)
    a, b = at(0.40), at(0.60)
    r = 0.14 * L
    return f" L {a[0]:.1f} {a[1]:.1f} A {r:.1f} {r:.1f} 0 1 {1 if sign > 0 else 0} {b[0]:.1f} {b[1]:.1f} L {x1:.1f} {y1:.1f}"

cell = 160
xs = list(range(0, W + cell, cell)); ys = list(range(0, H + cell, cell))
cuts = ""
for k, y in enumerate(ys[1:-1], 1):
    cuts += f"M 0 {y}"
    for i in range(len(xs) - 1):
        cuts += edge((xs[i], y), (xs[i + 1], y), 1 if (i + k) % 2 else -1)
for j, x in enumerate(xs[1:-1], 1):
    cuts += f" M {x} 0"
    for i in range(len(ys) - 1):
        cuts += edge((x, ys[i]), (x, ys[i + 1]), 1 if (i + j) % 2 else -1)

logo = base64.b64encode(open("profile.png", "rb").read()).decode()

# safe area: 1546 x 423 centred -> x 507..2053, y 508..931
chips = [("LEVEL 1 · QUICK THINKERS", "#1FD1C1"), ("LEVEL 2 · BRAIN TEASERS", "#FFB627"), ("LEVEL 3 · BUSINESS CASE", "#9B6BFF")]
chip_svg = ""
x = 960
for text, col in chips:
    w = 19 * len(text) * 0.64 + 44
    chip_svg += f'<rect x="{x}" y="838" width="{w:.0f}" height="58" rx="29" fill="none" stroke="{col}" stroke-width="4"/>'
    chip_svg += f'<text x="{x + w/2:.0f}" y="876" text-anchor="middle" font-family="Poppins" font-weight="600" font-size="19" letter-spacing="1.2" fill="{col}">{text}</text>'
    x += w + 16

svg = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>
<radialGradient id="bg" cx="50%" cy="50%" r="70%"><stop offset="0" stop-color="#1B2A5C"/><stop offset="1" stop-color="#0A1129"/></radialGradient>
<linearGradient id="fade" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#8A5CFF" stop-opacity="0.22"/><stop offset="0.5" stop-color="#5E8CF0" stop-opacity="0.06"/><stop offset="1" stop-color="#1FD1C1" stop-opacity="0.22"/></linearGradient>
<linearGradient id="title" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#B597FF"/><stop offset="1" stop-color="#4FE3D5"/></linearGradient>
<clipPath id="c"><circle cx="745" cy="720" r="200"/></clipPath>
</defs>
<rect width="{W}" height="{H}" fill="url(#bg)"/>
<path d="{cuts}" fill="none" stroke="url(#fade)" stroke-width="5"/>
<image x="545" y="520" width="400" height="400" clip-path="url(#c)" xlink:href="data:image/png;base64,{logo}"/>
<text x="960" y="680" font-family="Poppins" font-weight="800" font-size="104" fill="#FFFFFF">Curious Minds</text>
<text x="960" y="782" font-family="Poppins" font-weight="700" font-size="84" fill="url(#title)">Puzzles</text>
<text x="1345" y="782" font-family="Poppins" font-weight="500" font-size="44" fill="#C9D2F0">Pause. Think. Comment.</text>
{chip_svg}
</svg>'''
open("banner.svg", "w").write(svg)
