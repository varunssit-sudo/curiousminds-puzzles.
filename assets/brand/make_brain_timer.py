"""Brain shapes for the countdown: brain_mask.png (fill area) and brain_lines.png (outline + jigsaw lines).
Run from the repo root: python assets/brand/make_brain_timer.py (needs rsvg-convert)."""
import pathlib
import subprocess
import sys

sys.argv = sys.argv[:1]
here = pathlib.Path(__file__).parent
src = (here / "make_profile.py").read_text()
ns = {}
exec(src.split("svg = f'''")[0], ns)          # reuse brain + jigsaw paths from the logo
brain, cuts = ns["brain"], ns["cuts"]
out = here.parent / "templates"
mask = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="1000" viewBox="60 60 880 880">
<path d="{brain}" fill="#FFFFFF"/></svg>'''
lines = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="1000" viewBox="60 60 880 880">
<defs><clipPath id="c"><path d="{brain}"/></clipPath></defs>
<g clip-path="url(#c)"><path d="{cuts}" fill="none" stroke="#FFFFFF" stroke-opacity="0.22" stroke-width="9"/>
<path d="M 500 80 C 480 150 515 200 500 250 M 500 770 C 485 820 510 870 500 920" fill="none" stroke="#FFFFFF"
 stroke-opacity="0.3" stroke-width="14" stroke-linecap="round"/></g>
<path d="{brain}" fill="none" stroke="#FFFFFF" stroke-width="22" stroke-linejoin="round"/></svg>'''
for name, svg in (("brain_mask", mask), ("brain_lines", lines)):
    p = out / f"{name}.svg"
    p.write_text(svg)
    subprocess.run(["rsvg-convert", "-w", "520", "-h", "520", "-o", str(out / f"{name}.png"), str(p)], check=True)
    p.unlink()
print("brain timer shapes written")
