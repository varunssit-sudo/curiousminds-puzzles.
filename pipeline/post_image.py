"""Renders the polished 4:5 image post (1080x1350 JPEG) for Instagram and Facebook."""
import math

from PIL import Image, ImageDraw, ImageFilter

from common import TEMPLATES, font, hex_rgb

PW, PH = 1080, 1350
WHITE = (255, 255, 255)
SOFT = (205, 214, 245)


def _wrap(text, fnt, width):
    lines, line = [], ""
    for w in text.split():
        t = f"{line} {w}".strip()
        if fnt.getlength(t) <= width:
            line = t
        else:
            lines.append(line)
            line = w
    if line:
        lines.append(line)
    return lines


def _fit(text, max_w, max_h, start=78, minimum=36):
    for size in range(start, minimum - 1, -2):
        f = font("RoundBold", size)
        lines = _wrap(text, f, max_w)
        if len(lines) * size * 1.3 <= max_h:
            return f, lines, size
    f = font("RoundBold", minimum)
    return f, _wrap(text, f, max_w), minimum


def _glow(size, color, radius):
    g = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(g)
    w, h = size
    d.ellipse((w * 0.2, h * 0.2, w * 0.8, h * 0.8), fill=(*color, 120))
    return g.filter(ImageFilter.GaussianBlur(radius))


def render_post(p, level_cfg, level_no, out_path, handle="@curiousmindspuzzle", emojis=None):
    from common import screen_puzzle
    p = screen_puzzle(p)
    accent = hex_rgb(level_cfg["accent"])
    bg = Image.open(TEMPLATES / "background.png").convert("RGBA")
    # 4:5 crop from the tall background, scaled to fill
    scale = PW / bg.width
    bg = bg.resize((PW, int(bg.height * scale)), Image.LANCZOS)
    top = max(0, (bg.height - PH) // 3)
    im = bg.crop((0, top, PW, top + PH))

    # accent glows
    im.alpha_composite(_glow((900, 900), accent, 140), (-300, -320))
    im.alpha_composite(_glow((900, 900), (155, 93, 229), 160), (520, 820))

    d = ImageDraw.Draw(im)
    # header: logo + name
    logo = Image.open(TEMPLATES / "logo.png").convert("RGBA").resize((120, 120), Image.LANCZOS)
    im.alpha_composite(logo, (70, 62))
    d.text((210, 92), "CURIOUS MINDS", font=font("Bold", 40), fill=WHITE, anchor="lm")
    d.text((212, 140), "P U Z Z L E S", font=font("Medium", 26), fill=accent, anchor="lm")

    # level chip
    chip_text = f"LEVEL {level_no}  ·  {level_cfg['name'].upper()}"
    cf = font("Bold", 25)
    cw = int(cf.getlength(chip_text)) + 52
    d.rounded_rectangle((PW - 70 - cw, 92, PW - 70, 146), 27, fill=accent)
    d.text((PW - 70 - cw / 2, 119), chip_text, font=cf, fill=(18, 22, 46), anchor="mm")

    # card with shadow
    card_box = (70, 230, PW - 70, 1060)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((card_box[0] + 6, card_box[1] + 18, card_box[2] + 6, card_box[3] + 18), 48,
                                         fill=(0, 0, 0, 140))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(22)))
    card = Image.new("RGBA", im.size, (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle(card_box, 48, fill=(24, 30, 72, 235), outline=(*accent, 255), width=4)
    im.alpha_composite(card)
    d = ImageDraw.Draw(im)

    # big question-mark watermark inside the card
    qm = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(qm).text((PW - 175, 920), "?", font=font("Bold", 250), fill=(*accent, 30), anchor="mm")
    clip = Image.new("L", im.size, 0)
    ImageDraw.Draw(clip).rounded_rectangle(card_box, 48, fill=255)
    qm.putalpha(Image.composite(qm.getchannel("A"), Image.new("L", im.size, 0), clip))
    im.alpha_composite(qm)
    d = ImageDraw.Draw(im)

    d.text((PW / 2, 310), "CAN YOU SOLVE IT?", font=font("Display", 50), fill=accent, anchor="mm")
    d.line((PW / 2 - 90, 350, PW / 2 + 90, 350), fill=(*accent, 255), width=5)
    from visuals import emoji_png, pick_emojis, sequence
    from equations import is_equation, row_image
    if is_equation(p):                            # picture rows fill the card
        n = len(p["rows"])
        rh = {2: 170, 3: 150, 4: 125}.get(n, 115)
        rows = [row_image(r, rh, accent, max_w=880) for r in p["rows"]]
        step = (1030 - 400) / n
        for k, ri in enumerate(rows):
            cy = 400 + step * (k + 0.5)
            im.alpha_composite(ri, (int(PW / 2 - ri.width / 2), int(cy - ri.height / 2)))
        return _finish(im, accent, handle, out_path)
    from diagrams import draw as draw_diagram, has_diagram
    if has_diagram(p):                            # picture puzzle: the diagram on top, the question under it
        dimg = draw_diagram(p["diagram"], accent, 880, 400)
        im.alpha_composite(dimg, (int(PW / 2 - dimg.width / 2), int(600 - dimg.height / 2)))
        d = ImageDraw.Draw(im)
        f, lines, size = _fit(p["puzzle"], 800, 210, 60)
        lh = size * 1.3
        y0 = 815 + (230 - lh * len(lines)) / 2
        for i, ln in enumerate(lines):
            d.text((PW / 2, y0 + i * lh + lh / 2), ln, font=f, fill=WHITE, anchor="mm")
        return _finish(im, accent, handle, out_path)
    ems = [] if sequence(p["puzzle"]) else (emojis if emojis is not None else pick_emojis(p, use_gemini=False))
    imgs = [x for x in (emoji_png(e, 150) for e in ems) if x is not None][:3]
    for k, ic in enumerate(imgs):
        ex = PW / 2 + (k - (len(imgs) - 1) / 2) * 190
        im.alpha_composite(ic.rotate(6 * ((-1) ** k), resample=Image.BICUBIC, expand=True), (int(ex - 80), 385))
    d = ImageDraw.Draw(im)
    top_y, box_h = (560, 460) if imgs else (400, 620)
    f, lines, size = _fit(p["puzzle"], 800, box_h - 40, 72)
    lh = size * 1.3
    y0 = top_y + (box_h - lh * len(lines)) / 2
    for i, ln in enumerate(lines):
        d.text((PW / 2, y0 + i * lh + lh / 2), ln, font=f, fill=WHITE, anchor="mm")

    return _finish(im, accent, handle, out_path)


def _finish(im, accent, handle, out_path):
    d = ImageDraw.Draw(im)
    # call to action
    cta_f = font("Display", 50)
    cta = "Comment your answer"
    w = int(cta_f.getlength(cta)) + 110
    d.rounded_rectangle((PW / 2 - w / 2, 1110, PW / 2 + w / 2, 1196), 43, fill=WHITE)
    d.text((PW / 2 - 18, 1153), cta, font=cta_f, fill=(18, 22, 46), anchor="mm")
    ax = PW / 2 + w / 2 - 42                       # little down arrow
    d.polygon([(ax - 14, 1143), (ax + 14, 1143), (ax, 1166)], fill=accent)
    d.text((PW / 2, 1240), "Answer in the Reel  ·  new puzzle daily 7 PM Dubai", font=font("Medium", 30),
           fill=SOFT, anchor="mm")
    d.text((PW / 2, 1298), handle, font=font("Medium", 28), fill=(160, 172, 220), anchor="mm")

    im.convert("RGB").save(out_path, "JPEG", quality=93, optimize=True, progressive=True)
    return out_path
