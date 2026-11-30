"""Generate 1000x1500 Pinterest pins for makecv.org.

Run from the makecv folder:  python3 marketing/pinterest/make_pins.py
Writes marketing/pinterest/pins/<slug>.png plus pins.json (title, description, link, board, alt text and
publish slot per pin, in posting order).

Every pin's text comes from the page it links to: no invented stats or claims. Photos are from Unsplash
(photos/CREDITS.md); template previews are the site's own img/templates screenshots.
"""
import json
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(HERE, "pins")
FONT = os.path.join(HERE, "fonts", "PlusJakartaSans.ttf")
PHOTOS = os.path.join(HERE, "photos")

W, H = 1000, 1500
NAVY, BLUE, BG = (30, 58, 95), (37, 99, 235), (248, 250, 252)
INK, MUTED, LINE = (15, 23, 42), (71, 85, 105), (226, 232, 240)
GREEN, GREEN_BG = (21, 128, 61), (240, 253, 244)
RED, RED_BG = (185, 28, 28), (254, 242, 242)
SKY, SKY_BG = (191, 219, 254), (219, 234, 254)
WHITE = (255, 255, 255)


# --- drawing helpers -----------------------------------------------------------

def font(size, weight=800):
    f = ImageFont.truetype(FONT, size)
    f.set_variation_by_axes([weight])
    return f


def wrap(draw, text, f, width):
    words, lines, cur = [], [], ""
    for w in text.split():
        if draw.textlength(w, font=f) <= width or "-" not in w:
            words.append(w)
        else:  # a long token like Firstname-Lastname-Resume.pdf: allow a break after each hyphen
            parts = w.split("-")
            words += [p + "-" for p in parts[:-1]] + [parts[-1]]
            words = [x for x in words if x]
    words = [x for x in words if x]
    for w in words:
        t = (cur + w) if cur.endswith("-") else (cur + " " + w).strip()
        if draw.textlength(t, font=f) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + [cur]


def text_block(draw, xy, text, f, fill, width, spacing=1.12, align="left"):
    """Draw wrapped text; returns the y just below it."""
    x, y = xy
    lh = int(f.size * spacing)
    for line in wrap(draw, text, f, width):
        lx = x + (width - draw.textlength(line, font=f)) / 2 if align == "center" else x
        draw.text((lx, y), line, font=f, fill=fill)
        y += lh
    return y


def photo(name, size=(W, H), focus=(0.5, 0.5), darken=0.0):
    """Cover-crop a photo to size, keeping the focus point (fractions of width/height) in view."""
    w, h = size
    im = Image.open(os.path.join(PHOTOS, name)).convert("RGB")
    r = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    x = min(max(int(im.width * focus[0] - w / 2), 0), im.width - w)
    y = min(max(int(im.height * focus[1] - h / 2), 0), im.height - h)
    im = im.crop((x, y, x + w, y + h))
    if darken:
        im = Image.blend(im, Image.new("RGB", im.size, INK), darken)
    return im.convert("RGBA")


def template(slug, width):
    t = Image.open(os.path.join(ROOT, "img", "templates", f"{slug}.jpg")).convert("RGB")
    t = t.resize((width, round(t.height * width / t.width)), Image.LANCZOS)
    ImageDraw.Draw(t).rectangle([0, 0, t.width - 1, t.height - 1], outline=LINE)
    return t


def paste_paper(canvas, paper, center, angle=0, shadow=40):
    """Paste a sheet with a soft drop shadow, optionally rotated."""
    rgba = paper.convert("RGBA")
    if angle:
        rgba = rgba.rotate(angle, resample=Image.BICUBIC, expand=True)
    mask = rgba.split()[3]
    sh = Image.new("RGBA", rgba.size, (*INK, 0))
    sh.putalpha(mask.point(lambda a: int(a * 0.35)))
    pad = shadow * 2
    sh_big = Image.new("RGBA", (rgba.width + pad, rgba.height + pad), (0, 0, 0, 0))
    sh_big.paste(sh, (pad // 2, pad // 2))
    sh_big = sh_big.filter(ImageFilter.GaussianBlur(shadow / 2))
    cx, cy = center
    x, y = cx - rgba.width // 2, cy - rgba.height // 2
    canvas.paste(sh_big, (x - pad // 2 + 6, y - pad // 2 + shadow // 2), sh_big)
    canvas.paste(rgba, (x, y), rgba)


def chip(draw, x, y, text, f, fg, bg, pad=(22, 12)):
    w = draw.textlength(text, font=f)
    draw.rounded_rectangle([x, y, x + w + 2 * pad[0], y + f.size + 2 * pad[1]], radius=(f.size + 2 * pad[1]) // 2, fill=bg)
    draw.text((x + pad[0], y + pad[1] - f.size * 0.12), text, font=f, fill=fg)
    return x + w + 2 * pad[0]


def brand(canvas, x=50, y=1380, dark=False):
    """Logo mark + makecv.org, bottom-left (Pinterest overlays its buttons bottom-right)."""
    logo = Image.open(os.path.join(ROOT, "logo.png")).convert("RGBA").resize((64, 64), Image.LANCZOS)
    d = ImageDraw.Draw(canvas)
    f = font(36, 800)
    w = 64 + 16 + d.textlength("makecv.org", font=f) + 44
    d.rounded_rectangle([x, y, x + w, y + 88], radius=44, fill=NAVY if dark else WHITE)
    canvas.paste(logo, (x + 12, y + 12), logo)
    d.text((x + 12 + 64 + 16, y + 22), "makecv.org", font=f, fill=WHITE if dark else NAVY)


def check(draw, x, y, s, color):
    draw.line([(x, y + s * .55), (x + s * .38, y + s * .9), (x + s, y + s * .15)], fill=color, width=max(4, s // 6), joint="curve")


def cross(draw, x, y, s, color):
    w = max(4, s // 6)
    draw.line([(x, y), (x + s, y + s)], fill=color, width=w)
    draw.line([(x + s, y), (x, y + s)], fill=color, width=w)


def badge(draw, x, y, ok, size=44):
    """Round tick/cross badge."""
    fg, bg = (GREEN, GREEN_BG) if ok else (RED, RED_BG)
    draw.ellipse([x, y, x + size, y + size], fill=bg)
    m = size * 0.3
    (check if ok else cross)(draw, x + m, y + m, size - 2 * m, fg)


def number(draw, x, y, n, size=56, fg=WHITE, bg=BLUE):
    draw.ellipse([x, y, x + size, y + size], fill=bg)
    f = font(int(size * 0.5), 800)
    t = str(n)
    draw.text((x + (size - draw.textlength(t, font=f)) / 2, y + size * 0.2), t, font=f, fill=fg)


# --- layouts -------------------------------------------------------------------

def pin_template_on_desk(slug, name, photo_file, chips, focus=(0.5, 0.5), angle=-4):
    c = photo(photo_file, focus=focus)
    d = ImageDraw.Draw(c)
    d.rounded_rectangle([50, 50, 950, 420], radius=36, fill=WHITE)
    chip(d, 90, 88, "FREE TEMPLATE", font(26, 800), BLUE, SKY_BG)
    text_block(d, (90, 150), f"{name} Resume Template", font(76, 800), NAVY, 820, 1.08)
    x = 90
    for t in chips:
        x = chip(d, x, 336, t, font(26, 700), MUTED, (241, 245, 249)) + 12
    paste_paper(c, template(slug, 600), (520, 980), angle)
    brand(c)
    return c


def pin_collage(slugs, title, subtitle, band_photo=None, band_focus=(0.5, 0.5)):
    c = Image.new("RGBA", (W, H), BG)
    if band_photo:
        c.paste(photo(band_photo, (W, 560), band_focus, darken=0.55), (0, 0))
    else:
        ImageDraw.Draw(c).rectangle([0, 0, W, 560], fill=BLUE)
    d = ImageDraw.Draw(c)
    y = text_block(d, (70, 90), title, font(88, 800), WHITE, 860, 1.05, "center")
    text_block(d, (70, y + 24), subtitle, font(36, 600), SKY_BG, 860, 1.3, "center")
    left, mid, right = slugs
    paste_paper(c, template(left, 440), (275, 900), 6, shadow=24)
    paste_paper(c, template(right, 440), (725, 900), -6, shadow=24)
    paste_paper(c, template(mid, 500), (500, 870), 0, shadow=30)
    brand(c)
    return c


def pin_do_dont(title, subtitle, pairs, formula=None, labels=("DUTY", "ACHIEVEMENT"), size=34):
    c = Image.new("RGBA", (W, H), NAVY)
    d = ImageDraw.Draw(c)
    y = text_block(d, (70, 80), title, font(84, 800), WHITE, 860, 1.05)
    y = text_block(d, (70, y + 12), subtitle, font(36, 600), SKY, 860, 1.25)
    y += 30
    fb, fl = font(size, 600), font(24, 800)
    for bad, good in pairs:
        for label, text, fg, bg, mark in ((labels[0], bad, RED, RED_BG, cross), (labels[1], good, GREEN, GREEN_BG, check)):
            lines = wrap(d, text, fb, 760)
            hgt = 70 + len(lines) * int(size * 1.3) + 28
            d.rounded_rectangle([70, y, 930, y + hgt], radius=24, fill=bg)
            mark(d, 104, y + 32, 26, fg)
            d.text((148, y + 28), label, font=fl, fill=fg)
            text_block(d, (104, y + 76), text, fb, INK, 760, 1.3)
            y += hgt + 16
        y += 18
    if formula:
        d.rounded_rectangle([70, y, 930, y + 120], radius=24, outline=(96, 165, 250), width=3)
        text_block(d, (100, y + 20), formula[0], font(24, 800), (147, 197, 253), 800)
        text_block(d, (100, y + 54), formula[1], font(36, 800), WHITE, 800)
    brand(c)
    return c


def pin_list(photo_file, title, items, note, focus=(0.5, 0.5)):
    c = photo(photo_file, focus=focus, darken=0.05)
    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    y = text_block(d, (110, 200), title, font(80, 800), NAVY, 780, 1.06)
    d.rectangle([110, y + 20, 230, y + 28], fill=BLUE)
    y += 70
    f = font(44, 700)
    half = (len(items) + 1) // 2
    for i, it in enumerate(items):
        col, row = divmod(i, half)
        x, yy = 110 + col * 400, y + row * 84
        d.ellipse([x, yy + 18, x + 16, yy + 34], fill=BLUE)
        d.text((x + 34, yy), it, font=f, fill=INK)
    bottom = text_block(d, (110, y + half * 84 + 20), note, font(32, 600), MUTED, 780, 1.3) + 40
    # card sized to its content, text drawn on top of it
    ImageDraw.Draw(c).rounded_rectangle([60, 150, 940, bottom], radius=40, fill=WHITE)
    c.alpha_composite(card)
    brand(c, 60, 1370)
    return c


def pin_photo_steps(photo_file, title, subtitle, steps, focus=(0.5, 0.5), photo_h=560, kicker=None):
    """Photo on top, then a white panel with a headline and numbered steps (head + text)."""
    c = Image.new("RGBA", (W, H), WHITE)
    c.paste(photo(photo_file, (W, photo_h), focus), (0, 0))
    d = ImageDraw.Draw(c)
    y = photo_h + 50
    if kicker:
        chip(d, 70, photo_h - 34, kicker, font(28, 800), WHITE, BLUE)
    y = text_block(d, (70, y), title, font(68, 800), NAVY, 860, 1.08)
    if subtitle:
        y = text_block(d, (70, y + 6), subtitle, font(32, 600), MUTED, 860, 1.25)
    y += 26
    for i, (head, text) in enumerate(steps, 1):
        number(d, 70, y, i, 52)
        yy = text_block(d, (146, y + 6), head, font(34, 800), INK, 780, 1.2)
        if text:
            yy = text_block(d, (146, yy + 2), text, font(30, 500), MUTED, 780, 1.28)
        y = max(yy, y + 52) + 22
    brand(c, 50, 1390)
    return c


def pin_myth_fact(photo_file, title, myth, fact, focus=(0.5, 0.5)):
    c = photo(photo_file, focus=focus, darken=0.15)
    d = ImageDraw.Draw(c)
    d.rounded_rectangle([50, 60, 950, 360], radius=36, fill=NAVY)
    text_block(d, (90, 100), title, font(72, 800), WHITE, 820, 1.08)
    y = 420
    for label, text, fg, bg, ok in (("MYTH", myth, RED, RED_BG, False), ("FACT", fact, GREEN, GREEN_BG, True)):
        lines = wrap(d, text, font(38, 600), 760)
        hgt = 96 + len(lines) * 50 + 30
        d.rounded_rectangle([50, y, 950, y + hgt], radius=30, fill=bg)
        badge(d, 90, y + 32, ok, 48)
        d.text((156, y + 36), label, font=font(32, 800), fill=fg)
        text_block(d, (90, y + 100), text, font(38, 600), INK, 800, 1.3)
        y += hgt + 24
    brand(c)
    return c


def pin_rules(title, subtitle, rows, dark=False):
    """Light page of tick/cross rules."""
    bg, tc, sc = (NAVY, WHITE, SKY) if dark else (BG, NAVY, MUTED)
    c = Image.new("RGBA", (W, H), bg)
    d = ImageDraw.Draw(c)
    y = text_block(d, (70, 80), title, font(80, 800), tc, 860, 1.05)
    y = text_block(d, (70, y + 10), subtitle, font(34, 600), sc, 860, 1.25) + 30
    f = font(34, 600)
    for ok, text in rows:
        lines = wrap(d, text, f, 720)
        hgt = 40 + len(lines) * 44
        d.rounded_rectangle([70, y, 930, y + hgt], radius=22, fill=WHITE, outline=None if dark else LINE, width=2)
        badge(d, 96, y + (hgt - 46) // 2, ok, 46)
        text_block(d, (166, y + 20), text, f, INK, 720, 1.3)
        y += hgt + 14
    brand(c, dark=not dark)
    return c


def pin_table(title, subtitle, rows, photo_file=None, focus=(0.5, 0.5), photo_h=470):
    """Optional photo band, then a two-column table: bold key | value."""
    c = Image.new("RGBA", (W, H), WHITE)
    y = 70
    if photo_file:
        c.paste(photo(photo_file, (W, photo_h), focus), (0, 0))
        y = photo_h + 50
    d = ImageDraw.Draw(c)
    y = text_block(d, (70, y), title, font(72 if photo_file else 96, 800), NAVY, 860, 1.06)
    if subtitle:
        y = text_block(d, (70, y + 6), subtitle, font(40, 600), BLUE, 860, 1.25)
    y += 36
    size = 36 if photo_file else 40
    fk, fv = font(size, 800), font(size, 500)
    gap = 22 if photo_file else 34
    for key, val in rows:
        d.line([(70, y), (930, y)], fill=LINE, width=2)
        y1 = text_block(d, (70, y + gap), key, fk, NAVY, 380, 1.25)
        y2 = text_block(d, (480, y + gap), val, fv, INK, 450, 1.25)
        y = max(y1, y2) + gap - 4
    d.line([(70, y), (930, y)], fill=LINE, width=2)
    brand(c, 50, 1390)
    return c


def pin_two_col(title, cols, note):
    c = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(c)
    y = text_block(d, (70, 80), title, font(84, 800), NAVY, 860, 1.05) + 40
    top = y
    for i, (head, desc, items, color, bg) in enumerate(cols):
        x = 70 + i * 440
        d.rounded_rectangle([x, top, x + 420, 1180], radius=30, fill=bg)
        yy = text_block(d, (x + 34, top + 34), head, font(44, 800), color, 360, 1.1)
        yy = text_block(d, (x + 34, yy + 6), desc, font(26, 600), MUTED, 360, 1.3) + 26
        f = font(32, 700)
        for it in items:
            n = len(wrap(d, it, f, 300))
            hgt = 34 + n * 40
            d.rounded_rectangle([x + 34, yy, x + 386, yy + hgt], radius=min(36, hgt // 2), fill=WHITE)
            text_block(d, (x + 60, yy + 15), it, f, INK, 300, 1.25)
            yy += hgt + 16
    text_block(d, (70, 1220), note, font(34, 700), NAVY, 860, 1.3)
    brand(c)
    return c


def pin_skill_grid(title, subtitle, blocks):
    c = Image.new("RGBA", (W, H), NAVY)
    d = ImageDraw.Draw(c)
    y = text_block(d, (70, 80), title, font(84, 800), WHITE, 860, 1.05)
    y = text_block(d, (70, y + 10), subtitle, font(32, 600), SKY, 860, 1.25) + 34
    fchip = font(24, 700)
    for i, (field, skills) in enumerate(blocks):
        col, row = i % 2, i // 2
        x, yy = 70 + col * 440, y + row * 520
        d.rounded_rectangle([x, yy, x + 420, yy + 490], radius=28, fill=WHITE)
        text_block(d, (x + 30, yy + 28), field, font(36, 800), BLUE, 360)
        cx, cy = x + 30, yy + 96
        for s in skills:
            w = d.textlength(s, font=fchip) + 36
            if cx + w > x + 400:
                cx, cy = x + 30, cy + 60
            chip(d, cx, cy, s, fchip, INK, (241, 245, 249), pad=(18, 12))
            cx += w + 10
    brand(c)
    return c


def pin_select_test():
    """'Can you select a word in your PDF?' with a highlighted word on a real template."""
    c = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(c)
    y = text_block(d, (70, 80), "Is your PDF resume readable by ATS?", font(76, 800), NAVY, 860, 1.06)
    y = text_block(d, (70, y + 12), "Open it and try to select one word.", font(40, 700), BLUE, 860, 1.25) + 40
    # top part of a real template, enlarged, with a fake text selection on the name
    t = Image.open(os.path.join(ROOT, "img", "templates", "harvard.jpg")).convert("RGB").crop((0, 0, 640, 300))
    t = t.resize((860, round(300 * 860 / 640)), Image.LANCZOS).convert("RGBA")
    sel = Image.new("RGBA", t.size, (0, 0, 0, 0))
    # the name sits at x 246-392, y 50-69 in the 640px preview; scaled by 860/640
    ImageDraw.Draw(sel).rectangle([322, 60, 536, 100], fill=(37, 99, 235, 90))
    t.alpha_composite(sel)
    td = ImageDraw.Draw(t)
    td.line([(542, 54), (542, 106)], fill=INK, width=3)             # I-beam cursor
    td.line([(534, 54), (550, 54)], fill=INK, width=3)
    td.line([(534, 106), (550, 106)], fill=INK, width=3)
    paste_paper(c, t, (500, y + t.height // 2), 0, shadow=24)
    y += t.height + 50
    for ok, head, text in ((True, "It highlights?", "Real text. Applicant tracking systems can read it."),
                           (False, "Nothing selects?", "It's a picture of your resume: a scan, a phone photo or a design exported as an image.")):
        lines = wrap(d, text, font(30, 500), 720)
        hgt = 84 + len(lines) * 40 + 24
        d.rounded_rectangle([70, y, 930, y + hgt], radius=24, fill=WHITE, outline=LINE, width=2)
        badge(d, 96, y + 26, ok, 46)
        d.text((162, y + 28), head, font=font(34, 800), fill=GREEN if ok else RED)
        text_block(d, (162, y + 80), text, font(30, 500), INK, 720, 1.3)
        y += hgt + 16
    brand(c)
    return c


# --- "aesthetic" set: cream paper, serif headlines, handwritten notes ------------------
# Built for what people type into Pinterest search: "resume tips cheat sheet", "resume for teens",
# "resume aesthetic", "resume layout ideas", "cv photo", "resume examples".

CREAM, SAND, BLUSH = (246, 241, 233), (234, 223, 207), (242, 215, 207)
INK2, TERRA, SAGE, BROWN = (43, 42, 40), (192, 96, 70), (110, 130, 98), (120, 104, 90)
SERIF = os.path.join(HERE, "fonts", "DMSerifDisplay-Regular.ttf")
HAND = os.path.join(HERE, "fonts", "Caveat.ttf")


def serif(size):
    return ImageFont.truetype(SERIF, size)


def hand(size, weight=700):
    f = ImageFont.truetype(HAND, size)
    f.set_variation_by_axes([weight])
    return f


def rounded(im, radius):
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.width - 1, im.height - 1], radius=radius, fill=255)
    out = im.convert("RGBA")
    out.putalpha(mask)
    return out


def circle(im, size):
    im = im.convert("RGB")
    s = min(im.size)
    im = im.crop(((im.width - s) // 2, 0, (im.width - s) // 2 + s, s)).resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size - 1, size - 1], fill=255)
    out = im.convert("RGBA")
    out.putalpha(mask)
    return out


def arrow(draw, start, end, bend=0.25, color=TERRA, width=5):
    """Hand-drawn-looking curved arrow (quadratic bezier + open head)."""
    (x0, y0), (x1, y1) = start, end
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    cx, cy = mx - (y1 - y0) * bend, my + (x1 - x0) * bend
    pts = []
    for i in range(31):
        t = i / 30
        pts.append(((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x1,
                    (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y1))
    draw.line(pts, fill=color, width=width, joint="curve")
    import math
    ang = math.atan2(y1 - pts[-4][1], x1 - pts[-4][0])
    for da in (2.6, -2.6):
        draw.line([(x1, y1), (x1 + 26 * math.cos(ang + da), y1 + 26 * math.sin(ang + da))], fill=color, width=width)


def brand_soft(canvas, x=60, y=1395, pill=False):
    """Quiet brand line for the cream pins (on a cream pill when it sits on a photo)."""
    logo = Image.open(os.path.join(ROOT, "logo.png")).convert("RGBA").resize((52, 52), Image.LANCZOS)
    d = ImageDraw.Draw(canvas)
    if pill:
        d.rounded_rectangle([x - 14, y - 12, x + 66 + d.textlength("makecv.org", font=font(32, 800)) + 22, y + 64], radius=38, fill=(*CREAM, 255))
    canvas.paste(logo, (x, y), logo)
    d.text((x + 66, y + 8), "makecv.org", font=font(32, 800), fill=INK2)


def headline(d, y, kicker, title, size=88, width=860, x=70):
    if kicker:
        d.text((x, y), kicker, font=hand(48), fill=TERRA)
        y += 62
    return text_block(d, (x, y), title, serif(size), INK2, width, 1.04)


def pin_cheat_sheet(kicker, title, cards, footer_note, columns=2, body=26, head_size=28):
    """Cream 'cheat sheet': serif title + grid of sand cards (heading, lines)."""
    c = Image.new("RGBA", (W, H), CREAM)
    d = ImageDraw.Draw(c)
    y = headline(d, 64, kicker, title, 92) + 26
    cw = (860 - (columns - 1) * 20) // columns
    fh, fb = font(head_size, 800), font(body, 500)
    lh = int(body * 1.3)
    col_y = [y] * columns
    for head, lines in cards:
        col = col_y.index(min(col_y))
        x, yy = 70 + col * (cw + 20), col_y[col]
        body_h = sum(len(wrap(d, ln, fb, cw - 56)) for ln in lines) * lh
        hgt = 34 + head_size + 14 + body_h + 30
        d.rounded_rectangle([x, yy, x + cw, yy + hgt], radius=26, fill=SAND)
        d.text((x + 28, yy + 26), head.upper(), font=fh, fill=TERRA)
        ty = yy + 40 + head_size + 4
        for ln in lines:
            ty = text_block(d, (x + 28, ty), ln, fb, INK2, cw - 56, 1.3)
        col_y[col] = yy + hgt + 20
    if footer_note:
        text_block(d, (70, max(col_y) + 6), footer_note, hand(46), BROWN, 860, 1.1)
    brand_soft(c)
    return c


def pin_photo_notes(photo_file, kicker, title, notes, sub=None, focus=(0.5, 0.5), photo_h=640, note_size=50):
    """Rounded photo on cream, serif title, handwritten checklist."""
    c = Image.new("RGBA", (W, H), CREAM)
    ph = rounded(photo(photo_file, (880, photo_h), focus).convert("RGB"), 36)
    c.paste(ph, (60, 50), ph)
    d = ImageDraw.Draw(c)
    y = headline(d, 50 + photo_h + 30, kicker, title, 72)
    if sub:
        y = text_block(d, (70, y + 18), sub, font(30, 600), BROWN, 860, 1.25)
    y += 18
    for n in notes:
        d.ellipse([74, y + note_size * 0.38, 90, y + note_size * 0.38 + 16], fill=TERRA)
        y = text_block(d, (110, y), n, hand(note_size), INK2, 820, 1.0) + 8
    brand_soft(c)
    return c


def pin_annotated(slug, kicker, title, notes, bg_photo=None, focus=(0.5, 0.5), sheet_w=560, sheet_x=None, sheet_top=None):
    """A real template with handwritten notes and arrows pointing at it.
    notes: (text, (tx, ty) note position, (ax, ay) arrow tip in sheet-relative fractions)."""
    if bg_photo:
        c = photo(bg_photo, focus=focus)
        d = ImageDraw.Draw(c)
        d.rounded_rectangle([40, 40, 960, 330], radius=34, fill=(*CREAM, 255))
    else:
        c = Image.new("RGBA", (W, H), CREAM)
        d = ImageDraw.Draw(c)
    headline(d, 70, kicker, title, 74, 840, 80)
    sheet = template(slug, sheet_w)
    sx = sheet_x if sheet_x is not None else (W - sheet_w) // 2
    sy = sheet_top if sheet_top is not None else 380
    paste_paper(c, sheet, (sx + sheet_w // 2, sy + sheet.height // 2), 0, shadow=26)
    d = ImageDraw.Draw(c)
    for text, (tx, ty), (fx, fy) in notes:
        lines = wrap(d, text, hand(46), 300)
        w = max(d.textlength(ln, font=hand(46)) for ln in lines) + 36
        h = len(lines) * 46 + 24
        d.rounded_rectangle([tx, ty, tx + w, ty + h], radius=18, fill=(*BLUSH, 255))
        text_block(d, (tx + 18, ty + 6), text, hand(46), INK2, 300, 1.0)
        start = (tx + w / 2, ty + h + 4) if ty < sy + fy * sheet.height else (tx + w / 2, ty - 4)
        if tx > sx + sheet_w * fx:
            start = (tx - 4, ty + h / 2)
        elif tx + w < sx + sheet_w * fx:
            start = (tx + w + 4, ty + h / 2)
        arrow(d, start, (sx + sheet_w * fx, sy + sheet.height * fy))
    brand_soft(c, pill=bool(bg_photo))
    return c


def pin_layouts(kicker, title, items):
    """Three real templates side by side with handwritten 'best for' labels."""
    c = Image.new("RGBA", (W, H), CREAM)
    d = ImageDraw.Draw(c)
    y = headline(d, 64, kicker, title, 96) + 50
    tw = 296
    bottom = 0
    for i, (slug, name, best) in enumerate(items):
        x = 30 + i * 316
        t = template(slug, tw)
        paste_paper(c, t, (x + tw // 2 + 12, y + t.height // 2), (-3, 0, 3)[i], shadow=18)
        d = ImageDraw.Draw(c)
        ty = y + t.height + 44
        d.text((x + 12, ty), name, font=serif(52), fill=INK2)
        bottom = max(bottom, text_block(d, (x + 12, ty + 66), best, hand(48), TERRA, 290, 1.0))
    by = bottom + 50
    d.rounded_rectangle([70, by, 930, by + 150], radius=30, fill=SAND)
    text_block(d, (110, by + 26), "+ 11 more layouts", serif(48), INK2, 780)
    text_block(d, (110, by + 88), "all free: no sign-up, no watermark, instant PDF", font(28, 600), BROWN, 780)
    brand_soft(c)
    return c


def pin_photo_question(photos, title, sub, rows, note):
    """Two round portraits, serif question, country rows."""
    c = Image.new("RGBA", (W, H), CREAM)
    d = ImageDraw.Draw(c)
    for i, (f, focus) in enumerate(photos):
        im = photo(f, (900, 900), focus).convert("RGB")
        ci = circle(im, 340)
        c.paste(ci, (130 + i * 400, 60), ci)
    d.text((440, 240), "?", font=serif(150), fill=TERRA)
    y = text_block(d, (70, 440), title, serif(84), INK2, 860, 1.04, "center")
    y = text_block(d, (70, y + 6), sub, hand(52), TERRA, 860, 1.0, "center") + 30
    for place, rule, ok in rows:
        d.rounded_rectangle([70, y, 930, y + 96], radius=24, fill=SAND)
        d.text((104, y + 28), place, font=font(32, 800), fill=INK2)
        tw = d.textlength(rule, font=font(32, 600))
        d.text((896 - tw, y + 28), rule, font=font(32, 600), fill=SAGE if ok else TERRA)
        y += 112
    text_block(d, (70, y + 10), note, hand(44), BROWN, 860, 1.05, "center")
    brand_soft(c)
    return c


def pin_quotes(photo_file, kicker, title, quotes, note, focus=(0.5, 0.4)):
    """Photo strip on top, then summary examples as quote cards."""
    c = Image.new("RGBA", (W, H), CREAM)
    ph = rounded(photo(photo_file, (880, 420), focus).convert("RGB"), 36)
    c.paste(ph, (60, 50), ph)
    d = ImageDraw.Draw(c)
    y = headline(d, 500, kicker, title, 70) + 24
    for label, text in quotes:
        lines = wrap(d, text, font(28, 500), 760)
        hgt = 70 + len(lines) * 38 + 24
        d.rounded_rectangle([70, y, 930, y + hgt], radius=24, fill=WHITE)
        d.rectangle([70, y + 20, 78, y + hgt - 20], fill=TERRA)
        d.text((104, y + 22), label, font=hand(42), fill=TERRA)
        text_block(d, (104, y + 68), text, font(28, 500), INK2, 790, 1.35)
        y += hgt + 18
    text_block(d, (70, y + 4), note, font(24, 600), BROWN, 860, 1.3)
    brand_soft(c)
    return c


# --- the pins, in posting order --------------------------------------------------

SITE = "https://makecv.org"
PINS = [
    dict(slug="harvard-template-desk", board="Free Resume Templates", link=SITE + "/resume-templates/harvard",
         make=lambda: pin_template_on_desk("harvard", "Harvard", "NKmOzkCZ1dg.jpg", ("ATS-friendly", "No sign-up", "Free PDF")),
         title="Free Harvard Resume Template (ATS-Friendly, No Sign-Up)",
         description="A free Harvard-style resume template: one column, black and white, Education first. Fill it in online, preview it live and download a PDF with no sign-up and no watermark.",
         alt="Harvard-style one-column resume template on a white desk with coffee and a laptop"),
    dict(slug="ats-myth-fact", board="ATS-Friendly Resume Templates", link=SITE + "/ats-resume",
         make=lambda: pin_myth_fact("yx17UuZw1Ck.jpg", "Does a robot reject your resume?",
                                    "Software throws out most resumes because of their formatting.",
                                    "Automatic rejections usually come from the application's knockout questions. Messy formatting makes you rank lower in recruiter searches.",
                                    focus=(0.45, 0.5)),
         title="Does ATS Software Really Reject Your Resume? Myth vs Fact",
         description="What an applicant tracking system actually does with your resume: it parses, stores and makes it searchable. Learn the formatting rules that matter and get a 10-point ATS checklist.",
         alt="Magnifying glass on a desk with myth and fact cards about applicant tracking systems"),
    dict(slug="duties-vs-achievements", board="Resume Tips & Writing Guide", link=SITE + "/how-to-write-a-resume",
         make=lambda: pin_do_dont(
             "Write achievements, not duties", "How to write resume bullet points",
             [("Responsible for social media accounts.", "Grew Instagram followers from 2,000 to 11,000 in a year by moving to a 3-posts-a-week video schedule."),
              ("Handled stock and deliveries.", "Cut stock write-offs by about a third by introducing weekly date checks and first-in-first-out shelving.")],
             ("Formula", "Action verb + what you did + result")),
         title="Resume Bullet Points: Write Achievements, Not Duties",
         description="Turn resume duties into achievements with one pattern: action verb + what you did + result. Two before-and-after examples, plus a step-by-step guide to every resume section.",
         alt="Before-and-after resume bullet points: duties rewritten as achievements"),
    dict(slug="summary-formula", board="Resume Summary Examples", link=SITE + "/resume-summary-examples",
         make=lambda: pin_photo_steps("xQydhL4LmlA.jpg", "The paragraph recruiters read in full",
                                      "Your resume summary, in 4 parts:",
                                      [("Identity", "Your role and experience level."),
                                       ("Proof", "One specific, measurable achievement."),
                                       ("Fit", "Two or three skills from the job advert."),
                                       ("Direction", "The role you want next (optional).")],
                                      focus=(0.5, 0.45), kicker="RESUME SUMMARY"),
         title="Resume Summary Formula: The 4 Parts Recruiters Look For",
         description="The professional summary is often the only part of your resume read in full on the first pass. Use this 4-part formula, then adapt one of 20 resume summary examples.",
         alt="Recruiter reading a paper resume at a desk, with a four-step resume summary formula"),
    dict(slug="no-experience-counts", board="Student & First Job Resume", link=SITE + "/resume-with-no-experience",
         make=lambda: pin_photo_steps("ijhzqAm3N1Y.jpg", "No work experience? These count.",
                                      None,
                                      [("Volunteering", "Food banks, charity shops, events, youth groups."),
                                       ("School or university projects", "Group projects, science fairs, coursework."),
                                       ("Clubs, societies and sports", "Especially captain, treasurer or organiser."),
                                       ("Informal work", "Babysitting, tutoring, a family business."),
                                       ("Personal projects", "A website, an app, a channel, an online shop.")],
                                      focus=(0.5, 0.28), photo_h=520, kicker="FIRST RESUME"),
         title="Resume With No Work Experience? These 5 Things Count",
         description="Writing your first resume? Volunteering, school projects, clubs, informal work and personal projects all count as experience. See how to word them, with examples.",
         alt="Smiling graduate in cap and gown, with a list of what counts as experience on a first resume"),
    dict(slug="ats-formatting-rules", board="ATS-Friendly Resume Templates", link=SITE + "/ats-resume",
         make=lambda: pin_rules("ATS formatting rules that matter", "So the software reads every line of your resume",
                                [(True, "One reading column"),
                                 (False, "Work history in tables, text boxes or columns"),
                                 (True, "Standard headings: Summary, Work Experience, Education, Skills"),
                                 (False, "Clever headings like “My toolbox”"),
                                 (True, "Contact details in the body of the page"),
                                 (False, "Skill bars and star ratings: parsers only read the words"),
                                 (True, "The same date format everywhere")]),
         title="ATS Resume Formatting Rules: 7 Dos and Don'ts",
         description="Make your resume readable by applicant tracking systems: one column, standard headings, contact details in the page body and no skill bars. Plus a free ATS-friendly resume builder.",
         alt="Checklist of ATS resume formatting dos and don'ts"),
    dict(slug="minimalist-template-desk", board="Free Resume Templates", link=SITE + "/resume-templates/minimalist",
         make=lambda: pin_template_on_desk("minimalist", "Minimalist", "hD9nj1vvVgk.jpg", ("One column", "ATS-friendly", "Free PDF"), focus=(0.5, 0.5), angle=3),
         title="Minimalist Resume Template: Free, Clean and One Column",
         description="A clean minimalist resume template with dates in a left margin and no photo. Edit it online for free and download a PDF, with no sign-up and no watermark.",
         alt="Minimalist one-column resume template on a wooden desk next to a notebook and coffee"),
    dict(slug="hard-vs-soft-skills", board="Resume Skills & Keywords", link=SITE + "/resume-skills",
         make=lambda: pin_two_col("Hard skills vs soft skills", [
             ("Hard skills", "Teachable and testable", ["Excel", "SQL", "Bookkeeping", "Forklift licence", "Adobe Premiere"], BLUE, SKY_BG),
             ("Soft skills", "How you work", ["Negotiation", "Coaching", "Stakeholder management", "Conflict resolution"], GREEN, GREEN_BG)],
             "List hard skills in your Skills section. Prove soft skills in your experience."),
         title="Hard Skills vs Soft Skills for Your Resume (With Examples)",
         description="What counts as a hard skill and a soft skill, where each belongs on your resume, and how to choose and word skills so recruiters and ATS keyword searches find you.",
         alt="Two columns comparing hard skills and soft skills for a resume"),
    dict(slug="pdf-select-test", board="ATS-Friendly Resume Templates", link=SITE + "/ats-resume",
         make=pin_select_test,
         title="Is Your PDF Resume ATS-Friendly? The 5-Second Test",
         description="Open your PDF resume and try to select one word. If it highlights, it is real text that applicant tracking systems can read. If not, it is an image. Here's how to make a text-based PDF.",
         alt="Resume with the name highlighted as selected text, showing how to test whether a PDF is readable"),
    dict(slug="read-the-advert", board="Job Search & Interview Tips", link=SITE + "/how-to-write-a-resume",
         make=lambda: pin_photo_steps("eF7HN40WbAQ.jpg", "Before you write a word, read the job advert",
                                      "Highlight three things:",
                                      [("The job title", None),
                                       ("The must-have skills", None),
                                       ("The outcomes the role is responsible for", "“Grow pipeline”, “reduce waiting times”, “keep the books audit-ready”.")],
                                      focus=(0.55, 0.45), photo_h=600, kicker="JOB SEARCH"),
         title="Before You Write Your Resume, Highlight These 3 Things in the Job Advert",
         description="Every line of a strong resume points at the job advert. Highlight the job title, the must-have skills and the outcomes the role is responsible for, then write to them.",
         alt="Job interview at a round table, with three things to highlight in a job advert"),
    dict(slug="resume-length", board="Resume Tips & Writing Guide", link=SITE + "/resume-format",
         make=lambda: pin_table("How long should your resume be?", None,
                                [("Students and up to 5–7 years", "One page"),
                                 ("Experienced professionals and managers", "Two pages"),
                                 ("Executives", "Two pages, occasionally three"),
                                 ("UK CV", "Two sides of A4"),
                                 ("Academic CV", "As long as your publications need")],
                                photo_file="g_k5yBcyS98.jpg", focus=(0.5, 0.5)),
         title="How Long Should a Resume Be? One Page or Two",
         description="Resume length by career stage: one page for students and early career, two for experienced professionals and managers. Plus section order, file type, fonts and margins.",
         alt="Person reviewing printed resumes, with a table of resume length by career stage"),
    dict(slug="weak-vs-strong-summary", board="Resume Summary Examples", link=SITE + "/resume-summary-examples",
         make=lambda: pin_do_dont(
             "Your resume summary: weak vs strong", "Swap clichés for proof",
             [("Motivated, results-driven professional with excellent communication skills seeking a challenging role.",
               "Customer service team lead with 5 years in e-commerce support. Cut average first-response time from 9 hours to 2 by redesigning the ticket triage.")],
             ("Formula", "Identity + proof + fit + direction"), labels=("WEAK", "STRONG"), size=44),
         title="Resume Summary: Weak vs Strong Example",
         description="A weak resume summary lists clichés; a strong one names your role, proves it with one result and points at the job. See 20 resume summary examples you can adapt.",
         alt="Weak and strong resume summary examples side by side"),
    dict(slug="student-template-desk", board="Student & First Job Resume", link=SITE + "/resume-templates/student",
         make=lambda: pin_template_on_desk("student", "Student", "VieM9BdZKFo.jpg", ("Education first", "No sign-up", "Free PDF"), focus=(0.62, 0.5), angle=-3),
         title="Student Resume Template for Your First Job (Free)",
         description="A free student resume template that puts Education and Projects above Experience, so a first resume looks complete. Edit online and download a PDF, no sign-up.",
         alt="Student resume template on a white desk with a keyboard and coffee"),
    dict(slug="skills-by-job", board="Resume Skills & Keywords", link=SITE + "/resume-skills",
         make=lambda: pin_skill_grid("Resume skills by job", "Starting points. Keep only what's true for you.", [
             ("Customer service", ["Zendesk", "Salesforce Service Cloud", "Live chat", "Returns processing"]),
             ("Marketing", ["SEO", "Google Ads", "GA4", "Email automation", "A/B testing"]),
             ("Nursing", ["Patient assessment", "Medication administration", "IV therapy", "Wound care"]),
             ("Data analysis", ["SQL", "Python (pandas)", "Power BI", "Tableau", "A/B test analysis"])]),
         title="Resume Skills by Job: Examples for 4 Common Fields",
         description="Hard skills to put on your resume for customer service, marketing, nursing and data analysis, plus examples for 8 more fields and how to word them for ATS keyword searches.",
         alt="Grid of example resume skills for customer service, marketing, nursing and data analysis"),
    dict(slug="creative-template-studio", board="Creative Resume Design", link=SITE + "/resume-templates/creative",
         make=lambda: pin_template_on_desk("creative", "Creative", "6pMI--IXV-8.jpg", ("Colorful", "No sign-up", "Free PDF"), focus=(0.5, 0.5), angle=4),
         title="Creative Resume Template: Colorful and Free",
         description="A creative resume template with a gradient header and card layout for designers, marketers and anyone who wants to stand out. Edit online and download a free PDF.",
         alt="Creative resume template with a colorful header in a bright design studio"),
    dict(slug="resume-or-cv", board="Job Search & Interview Tips", link=SITE + "/resume-vs-cv",
         make=lambda: pin_table("Resume or CV?", "It depends where you apply.",
                                [("US and Canada", "Resume: 1–2 pages, no photo"),
                                 ("UK and Ireland", "CV: usually 2 pages, no photo"),
                                 ("Germany, Austria, Switzerland", "A professional photo is often expected"),
                                 ("Australia and New Zealand", "Both words used; often 2–3 pages"),
                                 ("Academic jobs, everywhere", "Academic CV: no length limit")]),
         title="Resume vs CV: Which One to Send, Country by Country",
         description="In the US a resume and a CV are different documents; in the UK a CV is simply a resume. Length, photo and personal-detail rules by country, and which document to send.",
         alt="Table comparing resume and CV conventions by country"),
    dict(slug="creative-collage", board="Creative Resume Design", link=SITE + "/resume-templates/creative",
         make=lambda: pin_collage(["bloom", "creative", "tech"], "Creative Resume Templates",
                                  "For designers, marketers and anyone who wants to stand out",
                                  band_photo="CXj2uFlySyI.jpg", band_focus=(0.5, 0.45)),
         title="Creative Resume Templates That Stand Out (Free)",
         description="Colorful and creative resume templates you can edit online for free: gradient headers, pastel cards and a dark tech layout. Download a PDF with no sign-up and no watermark.",
         alt="Three creative resume templates fanned out under a colorful photo"),
    dict(slug="uk-cv-rules", board="Job Search & Interview Tips", link=SITE + "/cv-template",
         make=lambda: pin_photo_steps("qFSQFSmfZkA.jpg", "Applying in the UK? 5 CV rules", None,
                                      [("Two sides of A4", "One page for school leavers and many graduates."),
                                       ("No photo, date of birth or marital status", None),
                                       ("Open with a personal statement", "Three or four sentences."),
                                       ("Most recent job first", None),
                                       ("References: not on the CV", "Provide them when asked.")],
                                      focus=(0.5, 0.55), photo_h=500, kicker="UK CV"),
         title="UK CV Format: 5 Rules for Applying in the UK and Ireland",
         description="How a UK CV differs from an American resume: two sides of A4, no photo or date of birth, a personal statement and no references. Free UK-style CV template.",
         alt="Handshake across a desk with a CV, and five UK CV rules"),
    dict(slug="14-free-templates-collage", board="Free Resume Templates", link=SITE + "/resume-templates",
         make=lambda: pin_collage(["professional", "harvard", "creative"], "14 Free Resume Templates", "No sign-up · No watermark · Instant PDF"),
         title="14 Free Resume Templates: No Sign-Up, No Watermark",
         description="Simple, modern, minimalist and creative resume templates you can edit online for free. Live preview, then download a PDF or a text-based ATS PDF. No account needed.",
         alt="Three free resume templates fanned out under a blue headline"),
    dict(slug="16-action-verbs", board="Resume Tips & Writing Guide", link=SITE + "/how-to-write-a-resume",
         make=lambda: pin_list("xxeAftHHq6E.jpg", "16 Action Verbs for Your Resume",
                               ["Led", "Built", "Launched", "Reduced", "Increased", "Negotiated", "Redesigned", "Automated",
                                "Trained", "Resolved", "Delivered", "Introduced", "Managed", "Analyzed", "Won", "Coordinated"],
                               "Vary them. “Responsible for” is not a verb that sells."),
         title="16 Action Verbs for Your Resume (Instead of “Responsible For”)",
         description="Strong action verbs to start your resume bullet points: led, built, launched, reduced, increased, negotiated and more. See how to pair each with a result in our resume writing guide.",
         alt="List of 16 resume action verbs on a white card over a desk with a mug"),
]


PINS_AESTHETIC = [
    dict(slug="resume-cheat-sheet", board="Resume Tips & Writing Guide", link=SITE + "/how-to-write-a-resume",
         make=lambda: pin_cheat_sheet("save for later", "The Resume Cheat Sheet", [
             ("Section order", ["Contact → Summary → Experience → Education → Skills"]),
             ("Length", ["1 page: students and up to 5–7 years", "2 pages: experienced pros and managers"]),
             ("Bullet formula", ["Action verb + what you did + result", "Add a number wherever you honestly can"]),
             ("Summary", ["Identity + proof + fit + direction", "2–4 sentences"]),
             ("ATS-friendly", ["One reading column", "Standard headings", "A text-based PDF"]),
             ("Skip it", ["Skill bars and star ratings", "“Responsible for”", "A photo in the US, Canada and UK"]),
             ("Strong verbs", ["Led, built, reduced, launched, trained, resolved, won"]),
             ("File type", ["Follow the job advert", "Otherwise send a text-based PDF"])],
             None, body=28, head_size=28),
         title="The Resume Cheat Sheet: Everything on One Page",
         description="Resume tips cheat sheet: section order, how long a resume should be, the bullet point formula, the summary formula, ATS-friendly rules and what to leave out. Save it for your next job application.",
         alt="Cream resume cheat sheet with cards for section order, length, bullet formula, summary, ATS and file type"),
    dict(slug="resume-for-teens", board="Student & First Job Resume", link=SITE + "/resume-with-no-experience",
         make=lambda: pin_photo_notes("xKJUnFwfz3s.jpg", "first job?", "Your first resume, with zero work experience",
                                      ["babysitting, tutoring, pet sitting", "volunteering and community events",
                                       "school projects and science fairs", "clubs, sports, being team captain",
                                       "your own website, channel or shop"],
                                      sub="All of these count as experience:", focus=(0.6, 0.45)),
         title="Resume for Teens: Your First Resume With No Work Experience",
         description="Writing a resume for your first job? Babysitting, tutoring, volunteering, school projects, clubs and personal projects all count. How to put them on a resume, with examples for teens and students.",
         alt="Teenager working on a laptop in a library, with handwritten notes about what counts as experience"),
    dict(slug="aesthetic-resume-template", board="Creative Resume Design", link=SITE + "/resume-templates/creative",
         make=lambda: pin_annotated("bloom", "free & editable", "Aesthetic Resume Template",
                                    [("soft pastel colors", (40, 470), (0.25, 0.06)),
                                     ("a little icon for every section", (40, 780), (0.06, 0.3)),
                                     ("download it as a PDF, free", (40, 1110), (0.2, 0.8))],
                                    bg_photo="eGdl_GpcAas.jpg", focus=(0.5, 0.6), sheet_w=520, sheet_x=430, sheet_top=400),
         title="Aesthetic Resume Template: Pastel, Free and Editable",
         description="A soft, pastel aesthetic resume template with a small icon for every section. Fill it in online, preview it live and download a free PDF with no sign-up and no watermark.",
         alt="Pastel aesthetic resume template on a beige desk with handwritten notes"),
    dict(slug="cv-photo-yes-or-no", board="Job Search & Interview Tips", link=SITE + "/resume-vs-cv",
         make=lambda: pin_photo_question([("mEZ3PoFGs_k.jpg", (0.5, 0.33)), ("iFgRcqHznqg.jpg", (0.5, 0.3))],
                                         "Should your CV have a photo?", "it depends where you apply",
                                         [("US and Canada", "Leave it out", False), ("UK and Ireland", "Leave it out", False),
                                          ("Germany, Austria, Switzerland", "Often expected", True), ("Gulf states", "Commonly included", True)],
                                         "every MakeCV template works with or without one"),
         title="Should You Put a Photo on Your CV? It Depends on the Country",
         description="CV photo or no photo? Leave it out in the US, Canada, the UK and Ireland; in German-speaking countries a professional photo is often expected. Country-by-country resume and CV rules.",
         alt="Two smiling professional headshots above a table of CV photo rules by country"),
    dict(slug="resume-layout-ideas", board="Free Resume Templates", link=SITE + "/resume-templates",
         make=lambda: pin_layouts("which one is you?", "Resume layout ideas",
                                  [("harvard", "Harvard", "best for ATS and formal jobs"),
                                   ("professional", "Professional", "two columns, room for a photo"),
                                   ("creative", "Creative", "for when you want to stand out")]),
         title="Resume Layout Ideas: Classic, Two-Column or Creative?",
         description="Three resume layouts and when to use each: a classic one-column Harvard layout for ATS, a two-column professional layout with a photo, and a creative layout that stands out. All free to edit.",
         alt="Three resume layouts side by side with handwritten notes on when to use each"),
    dict(slug="student-resume-example", board="Student & First Job Resume", link=SITE + "/resume-templates/student",
         make=lambda: pin_annotated("student", "resume example", "Student resume, explained",
                                    [("education goes first", (40, 470), (0.08, 0.2)),
                                     ("projects with a result", (40, 790), (0.08, 0.45)),
                                     ("skills from the job advert", (40, 1110), (0.08, 0.75))],
                                    sheet_w=540, sheet_x=420, sheet_top=360),
         title="Student Resume Example: What Goes Where",
         description="A student resume example with Education and Projects above Experience, so a first resume looks complete. Free student resume template: edit online and download a PDF, no sign-up.",
         alt="Student resume template with handwritten notes pointing at education, projects and skills"),
    dict(slug="resume-skills-cheat-sheet", board="Resume Skills & Keywords", link=SITE + "/resume-skills",
         make=lambda: pin_cheat_sheet("save for later", "Resume skills cheat sheet", [
             ("Customer service", ["Zendesk", "Live chat", "Returns processing"]),
             ("Retail", ["POS systems", "Cash handling", "Stock control"]),
             ("Administration", ["Microsoft 365", "Diary management", "Data entry"]),
             ("Marketing", ["SEO", "Google Ads", "GA4"]),
             ("Data analysis", ["SQL", "Power BI", "Excel (pivot tables)"]),
             ("Teaching", ["Lesson planning", "Assessment design", "Classroom technology"])],
             "keep only the skills you can prove — and use the advert's wording", body=36, head_size=32),
         title="Resume Skills Cheat Sheet: Hard Skills by Job",
         description="Hard skills to put on your resume for customer service, retail, administration, marketing, data analysis and teaching. Plus how to choose and word skills for ATS keyword searches.",
         alt="Cream cheat sheet of resume hard skills for six common jobs"),
    dict(slug="summary-examples-students", board="Resume Summary Examples", link=SITE + "/resume-summary-examples",
         make=lambda: pin_quotes("NXiIVnzBwZ8.jpg", "copy the structure", "Resume summary examples for students", [
             ("high-school student, first job", "Reliable high-school junior with a perfect attendance record and two years of volunteering at a community food bank, sorting donations and serving up to 150 families each Saturday. Friendly, punctual and available on weekends."),
             ("recent graduate", "Computer science graduate (2026) with internship experience building internal tools in Python and React. Shipped a dashboard used daily by a 30-person support team. Looking for a junior full-stack developer role.")],
             "Fictional examples: replace every detail with your own.", focus=(0.5, 0.42)),
         title="Resume Summary Examples for Students and Graduates",
         description="Resume summary examples for a high-school student's first job and a recent graduate, plus the 4-part formula behind them and 18 more examples you can adapt.",
         alt="Young woman writing at a cafe window, with two resume summary examples for students"),
    dict(slug="first-resume-mistakes", board="Resume Tips & Writing Guide", link=SITE + "/resume-with-no-experience",
         make=lambda: pin_photo_notes("u8SJfvk02GQ.jpg", "avoid these", "5 first-resume mistakes",
                                      ["leaving it at half a page", "listing duties instead of results",
                                       "an unprofessional email address", "typos (read it aloud!)", "one resume for every job"],
                                      focus=(0.5, 0.42), photo_h=700, note_size=60),
         title="5 First Resume Mistakes to Avoid (Students and Teens)",
         description="Common mistakes on a first resume: leaving it at half a page, listing duties instead of results, an unprofessional email address, typos and sending one resume to every job. How to fix each one.",
         alt="Young woman with a notebook among plants, with five handwritten first-resume mistakes"),
]


# --- round 3 (30 Nov 2026): more cheat sheets ---------------------------------------
# Analytics 31 Oct–30 Nov: "The Resume Cheat Sheet" had 760 of 1.59k impressions, 22 of 23 saves and a 13.2%
# engagement rate; "Resume skills cheat sheet" was third (146 impressions, 7.5%). Both are the cream cheat-sheet
# layout above. Outbound clicks were 2 in total, so every round-3 pin ends with a handwritten line pointing at the
# page it links to. Every fact comes from that page.

CTA = "free templates + the full guide at makecv.org →"


def cta_bar(canvas, line, y=1250, color=TERRA):
    """Big terracotta call to action at the bottom: what you get + the URL, readable in the grid thumbnail."""
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([50, y, 950, y + 200], radius=36, fill=color)
    logo = Image.open(os.path.join(ROOT, "logo.png")).convert("RGBA").resize((84, 84), Image.LANCZOS)
    d.rounded_rectangle([78, y + 58, 78 + 84, y + 58 + 84], radius=20, fill=WHITE)
    canvas.paste(logo, (78, y + 58), logo)
    size = 38
    while size > 26 and d.textlength(line, font=font(size, 700)) > 720:
        size -= 1
    d.text((192, y + 40), line, font=font(size, 700), fill=(255, 237, 228))
    d.text((192, y + 112), "makecv.org  →", font=font(56, 800), fill=WHITE)


def cheat_height(cards, columns, body, head_size, width=860):
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    cw = (width - (columns - 1) * 20) // columns
    fb, lh = font(body, 500), int(body * 1.3)
    col_y = [0] * columns
    for head, lines in cards:
        col = col_y.index(min(col_y))
        body_h = sum(len(wrap(d, ln, fb, cw - 56)) for ln in lines) * lh
        col_y[col] += 34 + head_size + 14 + body_h + 30 + 20
    return max(col_y)


def pin_cheat_fit(kicker, title, cards, columns=2, bottom=1225):
    """pin_cheat_sheet with the largest text that still ends above the CTA bar."""
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    top = 64 + (62 if kicker else 0) + len(wrap(d, title, serif(92), 860)) * int(92 * 1.04) + 26
    for body in range(48, 25, -1):
        head = max(26, round(body * 0.82))
        if top + cheat_height(cards, columns, body, head) <= bottom:
            break
    return pin_cheat_sheet(kicker, title, cards, None, columns=columns, body=body, head_size=head)


def round3(pin_img, line, color=TERRA, bg=CREAM):
    """Wrap a round-3 pin: paint over the soft brand line and add the CTA bar."""
    c = pin_img
    ImageDraw.Draw(c).rectangle([0, 1240, W, H], fill=bg)
    cta_bar(c, line, color=color)
    return c


def pin_template_sheet(kicker, title, items, note):
    """Cheat sheet of real template previews: 2 x 3 grid, name, ATS rating, who it's for."""
    c = Image.new("RGBA", (W, H), CREAM)
    d = ImageDraw.Draw(c)
    y = headline(d, 64, kicker, title, 88) + 30
    cw, gap, rh = 270, 25, 452
    for i, (slug, name, ats, good) in enumerate(items):
        col, row = i % 3, i // 3
        x, yy = 70 + col * (cw + gap), y + row * rh
        d.rounded_rectangle([x, yy, x + cw, yy + rh - 18], radius=24, fill=SAND)
        t = template(slug, 170)
        c.paste(t, (x + (cw - t.width) // 2, yy + 18))
        d = ImageDraw.Draw(c)
        ty = yy + 18 + t.height + 10
        d.text((x + 20, ty), name, font=serif(36), fill=INK2)
        d.text((x + 20, ty + 44), f"ATS: {ats}", font=font(20, 800), fill=TERRA)
        text_block(d, (x + 20, ty + 72), good, font(21, 600), INK2, cw - 40, 1.18)
    if note:
        text_block(d, (70, y + 2 * rh + 4), note, hand(44), BROWN, 860, 1.1)
    brand_soft(c)
    return c



SAGE_BG, SAGE_D, NAVY2 = (229, 236, 222), (84, 108, 74), (31, 45, 74)
PEACH, PAPER, BLUE_LINE, RED_LINE = (255, 196, 170), (253, 251, 245), (205, 220, 238), (236, 170, 165)
MARKER = (255, 236, 150)


def fit_size(measure, top, bottom=1225, hi=40, lo=22):
    """Largest size in [lo, hi] for which top + measure(size) <= bottom."""
    for size in range(hi, lo - 1, -1):
        if top + measure(size) <= bottom:
            return size
    return lo


def title_top(d, kicker, title, size=88, width=860):
    return 64 + (62 if kicker else 0) + len(wrap(d, title, serif(size), width)) * int(size * 1.04)


def pin_copy_paste(kicker, title, items, note):
    """Sage page of ready-to-adapt examples: a job chip + the example text on a white card."""
    c = Image.new("RGBA", (W, H), SAGE_BG)
    d = ImageDraw.Draw(c)
    y = headline(d, 64, kicker, title, 84) + 30

    def card_h(size, text):
        return 26 + 44 + 14 + len(wrap(d, text, font(size, 500), 780)) * int(size * 1.34) + 28

    size = fit_size(lambda s: sum(card_h(s, t) + 18 for _, t in items) + 70, y, hi=34, lo=22)
    for job, text in items:
        h = card_h(size, text)
        d.rounded_rectangle([70, y, 930, y + h], radius=26, fill=WHITE)
        d.rounded_rectangle([70, y, 82, y + h], radius=6, fill=SAGE_D)
        chip(d, 104, y + 22, job.upper(), font(22, 800), WHITE, SAGE_D, pad=(18, 9))
        text_block(d, (104, y + 26 + 44 + 14), text, font(size, 500), INK2, 780, 1.34)
        y += h + 18
    text_block(d, (70, y + 4), note, hand(42), SAGE_D, 860, 1.05)
    brand_soft(c)
    return c


def pin_rewrite(kicker, title, pairs, tip):
    """Notebook page: the weak line crossed out in pencil, the rewrite in ink underneath."""
    c = Image.new("RGBA", (W, H), PAPER)
    d = ImageDraw.Draw(c)
    for ly in range(330, 1240, 52):
        d.line([(0, ly), (W, ly)], fill=BLUE_LINE, width=2)
    d.line([(52, 0), (52, H)], fill=RED_LINE, width=3)
    y = headline(d, 64, kicker, title, 86, 840, 90) + 34
    fb, fa = hand(56), font(40, 700)
    for before, after in pairs:
        d.text((90, y), "BEFORE", font=font(22, 800), fill=BROWN)
        y += 34
        lines = wrap(d, before, fb, 820)
        for ln in lines:
            d.text((90, y), ln, font=fb, fill=(140, 132, 124))
            w = d.textlength(ln, font=fb)
            d.line([(86, y + 30), (94 + w, y + 26)], fill=TERRA, width=4)
            y += 58
        y += 12
        d.text((90, y), "AFTER", font=font(22, 800), fill=SAGE_D)
        y += 34
        y = text_block(d, (90, y), after, fa, INK2, 820, 1.3) + 40
    lines = wrap(d, tip, font(30, 600), 780)
    h = len(lines) * 40 + 40
    d.rounded_rectangle([80, y, 920, y + h], radius=14, fill=MARKER)
    text_block(d, (110, y + 20), tip, font(30, 600), INK2, 780, 1.33)
    brand_soft(c)
    return c


def pin_fill_blank(kicker, title, parts, example, example_label):
    """Navy page: a formula with dashed blanks to fill in, then a filled-in example on a cream card."""
    c = Image.new("RGBA", (W, H), NAVY2)
    d = ImageDraw.Draw(c)
    d.text((70, 64), kicker, font=hand(48), fill=PEACH)
    y = text_block(d, (70, 126), title, serif(84), CREAM, 860, 1.04) + 40
    ft, fl = font(38, 700), hand(44)
    x, line_h = 70, 78
    for kind, txt in parts:
        if kind == "text":
            for word in txt.split(" "):
                if not word:
                    continue
                w = d.textlength(word + " ", font=ft)
                if x + w > 930:
                    x, y = 70, y + line_h
                d.text((x, y + 14), word, font=ft, fill=CREAM)
                x += w
        else:
            w = d.textlength(txt, font=fl) + 36
            if x + w > 930:
                x, y = 70, y + line_h
            d.rounded_rectangle([x, y + 4, x + w, y + 64], radius=14, outline=PEACH, width=3, fill=(46, 62, 96))
            d.text((x + 18, y + 10), txt, font=fl, fill=PEACH)
            x += w + 12
    y += line_h + 30
    size = fit_size(lambda s: 70 + len(wrap(d, example, font(s, 500), 780)) * int(s * 1.35) + 40, y, hi=32, lo=22)
    h = 70 + len(wrap(d, example, font(size, 500), 780)) * int(size * 1.35) + 30
    d.rounded_rectangle([70, y, 930, y + h], radius=26, fill=CREAM)
    d.text((104, y + 24), example_label.upper(), font=font(22, 800), fill=TERRA)
    text_block(d, (104, y + 62), example, font(size, 500), INK2, 780, 1.35)
    return c


def pin_swap(kicker, title, rows):
    """Cream page of 'instead of → write' pairs: blush card, arrow, sage card."""
    c = Image.new("RGBA", (W, H), CREAM)
    d = ImageDraw.Draw(c)
    y = headline(d, 64, kicker, title, 86) + 24
    d.text((70, y), "INSTEAD OF", font=font(22, 800), fill=TERRA)
    d.text((540, y), "WRITE", font=font(22, 800), fill=SAGE_D)
    y += 40
    cw = 390

    def row_h(size, a, b):
        return max(len(wrap(d, a, font(size, 500), cw - 48)), len(wrap(d, b, font(size, 600), cw - 48))) * int(size * 1.3) + 44

    size = fit_size(lambda s: sum(row_h(s, a, b) + 16 for a, b in rows), y, hi=32, lo=20)
    for a, b in rows:
        h = row_h(size, a, b)
        d.rounded_rectangle([70, y, 70 + cw, y + h], radius=22, fill=BLUSH)
        text_block(d, (94, y + 22), a, font(size, 500), INK2, cw - 48, 1.3)
        arrow(d, (70 + cw + 10, y + h / 2), (540 - 12, y + h / 2), bend=0.0, color=BROWN, width=4)
        d.rounded_rectangle([540, y, 540 + cw, y + h], radius=22, fill=SAGE_BG)
        text_block(d, (564, y + 22), b, font(size, 600), INK2, cw - 48, 1.3)
        y += h + 16
    brand_soft(c)
    return c


def pin_checklist(kicker, title, items):
    """Printable-looking checklist: white sheet on a clipboard, a square box per item."""
    c = Image.new("RGBA", (W, H), SAND)
    d = ImageDraw.Draw(c)
    y = headline(d, 64, kicker, title, 84) + 50
    d.rounded_rectangle([70, y, 930, 1222], radius=20, fill=WHITE)
    d.rounded_rectangle([400, y - 26, 600, y + 26], radius=14, fill=BROWN)
    yy = y + 56
    avail = 1222 - 30 - yy

    def total(size):
        return sum(len(wrap(d, it, font(size, 500), 700)) * int(size * 1.3) + 30 for it in items)

    size = fit_size(total, 0, avail, hi=34, lo=20)
    for it in items:
        lines = wrap(d, it, font(size, 500), 700)
        d.rounded_rectangle([110, yy + 2, 110 + size, yy + 2 + size], radius=6, outline=INK2, width=3)
        text_block(d, (110 + size + 26, yy - 2), it, font(size, 500), INK2, 700, 1.3)
        yy += len(lines) * int(size * 1.3) + 14
        d.line([(110, yy), (890, yy)], fill=(232, 226, 216), width=2)
        yy += 16
    return c

PINS_ROUND3 = [
    dict(slug="summary-copy-paste", board="Resume Summary Examples", link=SITE + "/resume-summary-examples",
         make=lambda: round3(pin_copy_paste("copy, then make it yours", "Resume summary examples by job", [
             ("Customer service", "Customer service representative with 3 years in a high-volume telecom contact centre, handling 60+ calls a day with a 94% satisfaction score. Calm with escalations, quick on CRM systems, and fluent in English and Spanish."),
             ("Retail assistant", "Retail sales assistant with 2 years at a busy high-street fashion store. Regularly top three for add-on sales and trusted with opening, closing and cash reconciliation. Looking for a supervisor role."),
             ("Admin assistant", "Administrative assistant supporting a 12-person leadership team. Introduced a shared calendar and booking process that ended double-bookings of meeting rooms. Advanced in Microsoft 365 and comfortable handling confidential information.")],
             "fictional examples: swap in your own numbers"), "20 summary examples, one per job", SAGE_D, SAGE_BG),
         title="Resume Summary Examples by Job: Customer Service, Retail and Admin",
         description="Three resume summary examples you can adapt: customer service representative, retail sales assistant and administrative assistant. Each one names the role, proves it with a number and lists skills from the advert. Fictional examples: replace every detail with your own.",
         alt="Sage green pin with three resume summary examples for customer service, retail and admin jobs, and a link to makecv.org"),
    dict(slug="duty-to-achievement-rewrite", board="Resume Tips & Writing Guide", link=SITE + "/how-to-write-a-resume",
         make=lambda: round3(pin_rewrite("cross it out, write this", "Turn duties into achievements", [
             ("Responsible for social media accounts.", "Grew Instagram followers from 2,000 to 11,000 in a year by moving to a 3-posts-a-week video schedule."),
             ("Handled stock and deliveries.", "Cut stock write-offs by about a third by introducing weekly date checks and first-in-first-out shelving.")],
             "No exact numbers? Use scale, frequency or a before-and-after. Never invent figures: you will be asked about them."),
             "The step-by-step resume guide", TERRA, PAPER),
         title="Resume Bullet Points: How to Turn Duties Into Achievements (Before and After)",
         description="Two resume bullet points rewritten from duties into achievements, using the formula action verb + what you did + result. No exact numbers? Use scale, frequency or a before-and-after comparison, and never invent figures.",
         alt="Notebook-style pin with two weak resume bullets crossed out and rewritten as achievements, plus a tip on numbers"),
    dict(slug="personal-statement-fill-in", board="Resume Summary Examples", link=SITE + "/cv-template",
         make=lambda: round3(pin_fill_blank("fill in the blanks", "Write your CV personal statement", [
             ("blank", "role or identity"), ("text", "with"), ("blank", "X years / background"), ("text", "in"),
             ("blank", "area."), ("blank", "one specific achievement."), ("blank", "key skills from the advert."),
             ("text", "Looking for"), ("blank", "type of role"), ("text", "where I can"), ("blank", "contribution.")],
             "Recent Geography graduate (2:1, University of Leeds) with strong data and mapping skills from a dissertation using QGIS and census data. Organised a 40-volunteer campus recycling scheme. Looking for a graduate role in environmental consultancy.",
             "Filled in (fictional graduate example)"), "Free UK CV templates + the CV guide", TERRA, NAVY2),
         title="Fill-in-the-Blank Personal Statement for Your CV (With an Example)",
         description="A fill-in-the-blank formula for a CV personal statement: role, years or background, area, one specific achievement, key skills from the advert, and the role you want next. Plus a filled-in graduate example (fictional) to copy the structure from.",
         alt="Navy pin with a fill-in-the-blank personal statement formula and a filled-in graduate example"),
    dict(slug="harvard-explained", board="Free Resume Templates", link=SITE + "/resume-templates/harvard",
         make=lambda: round3(pin_annotated("harvard", "what goes where", "The Harvard resume, explained",
                                           [("centred name, one contact line", (40, 330), (0.32, 0.03)),
                                            ("Education goes first", (40, 560), (0.04, 0.17)),
                                            ("organisation + place, then role + dates", (40, 780), (0.04, 0.38)),
                                            ("bullets: a verb, then a result", (40, 1040), (0.1, 0.5))],
                                           sheet_w=500, sheet_x=450, sheet_top=330), "Free Harvard template, no sign-up"),
         title="Harvard Resume Format Explained: What Goes Where (Free Template)",
         description="The Harvard resume format, explained: a centred name with one contact line, Education first, each entry with the organisation and place then your role and dates, and bullets that start with a verb and end with a result. Free template, one column, ATS-safe.",
         alt="Harvard resume template with handwritten notes pointing at the name line, education, entry headers and bullets"),
    dict(slug="skills-write-this-not-that", board="Resume Skills & Keywords", link=SITE + "/resume-skills",
         make=lambda: round3(pin_swap("small swaps, big difference", "Resume skills: write this, not that", [
             ("spreadsheets", "Microsoft Excel (the advert's exact words)"),
             ("CRM (Salesforce)", "Salesforce CRM"),
             ("communication", "Resolved escalated complaints for a 40-store region"),
             ("skill bars and percentages", "the level in words, if it matters"),
             ("email, internet", "nothing: they're assumed"),
             ("a list of 25 skills", "six to twelve that match the advert")]),
             "How to choose and word your skills"),
         title="Resume Skills: Write This, Not That (6 Quick Swaps)",
         description="Six quick fixes for the skills on your resume: use the advert's exact wording, prove soft skills with an achievement, write levels in words instead of bars, drop basics like email, and keep six to twelve skills that match the job.",
         alt="Cream pin with six pairs of resume skill wording, instead of on the left and write on the right"),
    dict(slug="ats-printable-checklist", board="ATS-Friendly Resume Templates", link=SITE + "/ats-resume",
         make=lambda: round3(pin_checklist("tick before you apply", "ATS resume checklist", [
             "Text-based file (PDF or .docx, as the advert asks)",
             "One reading column for experience and education",
             "Standard section headings",
             "Name, email, phone and city in the page body",
             "Job title, employer and dates on every role",
             "Skills written as words, in the advert's wording",
             "No text inside images, charts or icons",
             "Acronyms spelled out once",
             "File name: Firstname-Lastname-Resume.pdf",
             "Passed the select-and-paste test"]),
             "Free ATS templates + the ATS guide", TERRA, SAND),
         title="ATS Resume Checklist: Tick These 10 Boxes Before You Apply",
         description="A printable 10-point ATS resume checklist: text-based file, one reading column, standard headings, contact details in the page body, consistent role details, skills in the advert's wording, no text in images, acronyms spelled out, file name, and the free select-and-paste test.",
         alt="Clipboard checklist with ten ATS resume checks and empty tick boxes"),
    dict(slug="resume-skills-cheat-sheet-2", board="Resume Skills & Keywords", link=SITE + "/resume-skills",
         make=lambda: round3(pin_cheat_fit("part 2 · save for later", "Resume skills cheat sheet", [
             ("Nursing", ["Patient assessment", "Medication administration", "Wound care"]),
             ("Sales", ["Prospecting", "HubSpot / Salesforce", "Pipeline forecasting"]),
             ("Accounting", ["Reconciliations", "Month-end close", "Xero, SAP"]),
             ("Software engineering", ["TypeScript, Python, Go", "SQL, CI/CD", "AWS / GCP / Azure"]),
             ("Project management", ["Agile / Scrum", "Budgeting", "Jira, MS Project"]),
             ("Trades & logistics", ["Forklift licence", "HGV / CDL licence", "Health and safety"])],
             ), "Skills for 12 jobs + a free resume builder"),
         title="Resume Skills by Job, Part 2: Nursing, Sales, Accounting, Tech and More",
         description="More hard skills to put on your resume: nursing, sales, accounting, software engineering, project management, trades and logistics. Starting points, not lists to copy: keep only what's true and relevant to the advert.",
         alt="Cream cheat sheet of resume hard skills for nursing, sales, accounting, software engineering, project management and trades"),
    dict(slug="template-picker-cheat-sheet", board="Free Resume Templates", link=SITE + "/resume-templates",
         make=lambda: round3(pin_template_sheet("which one is yours?", "Resume template cheat sheet", [
             ("harvard", "Harvard", "Best", "Graduates, finance, consulting, law"),
             ("classic", "Classic", "Best", "Traditional employers, first jobs"),
             ("student", "Student", "Best", "Students, internships, first jobs"),
             ("minimalist", "Minimalist", "Best", "Finance, consulting, management"),
             ("professional", "Professional", "Good", "Corporate roles, any industry"),
             ("executive", "Executive", "Good", "Senior and leadership roles")],
             None), "All 14 templates free, no sign-up"),
         title="Which Resume Template Should You Use? A Cheat Sheet by Job",
         description="Six free resume templates and who each one suits: Harvard for graduates, finance and law; Classic for first jobs; Student for internships; Minimalist; Professional for corporate roles; Executive for leadership. Edit online, free PDF, no sign-up.",
         alt="Cream cheat sheet with six resume template previews, their ATS rating and who each one is for"),
]


if __name__ == "__main__":
    import sys
    os.makedirs(OUT, exist_ok=True)
    meta = []
    todo = (PINS_ROUND3 if "--round3" in sys.argv else
            PINS_AESTHETIC if "--aesthetic" in sys.argv else PINS + PINS_AESTHETIC)
    for p in todo:
        im = p["make"]().convert("RGB")
        path = os.path.join(OUT, p["slug"] + ".png")
        im.save(path, optimize=True)
        meta.append({k: p[k] for k in ("slug", "board", "title", "description", "link", "alt")})
        print("wrote", os.path.relpath(path, ROOT))
    with open(os.path.join(OUT, "pins-round3.json" if "--round3" in sys.argv else "pins.json"), "w") as f:
        json.dump(meta, f, indent=1, ensure_ascii=False)
