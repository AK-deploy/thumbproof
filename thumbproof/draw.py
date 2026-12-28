"""Put the result back on the page: a thumbprint, a yellow Check or a pink Not found beside each value."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WEB = Path(__file__).resolve().parent.parent / "web"
TAG = {"review": ("Check", "#ffd94f"), "abstain": ("Not found", "#f4a9b8")}


def label_line(name, lines):
    """The printed label of a field, for values that have no place of their own on the page."""
    from rapidfuzz import fuzz
    best = max(lines, key=lambda ln: fuzz.partial_ratio(name.lower(), ln.text.lower()), default=None)
    return best.box if best and fuzz.partial_ratio(name.lower(), best.text.lower()) >= 75 else None


def stamp(image, rows, lines=()):
    im = image.convert("RGB").copy()
    h = max(26, im.height // 42)
    ink = Image.open(WEB / "stamp.png").convert("RGBA")
    ink = ink.resize((int(h * 1.5 * ink.width / ink.height), int(h * 1.5)), Image.LANCZOS)
    font = ImageFont.truetype(str(WEB / "fonts" / "AnekLatin.ttf"), int(h * .72))
    font.set_variation_by_axes([700, 90])
    d = ImageDraw.Draw(im)
    for r in rows:
        box = (r["boxes"] or [None])[0] or label_line(r["name"], lines)
        if not box:
            continue
        x, y = box[2] + h // 3, (box[1] + box[3]) // 2
        if r["status"] == "accept":
            im.paste(ink, (min(x, im.width - ink.width), y - ink.height // 2), ink)
        else:
            text, colour = TAG[r["status"]]
            w = d.textlength(text, font=font) + h * .8
            x = min(x, im.width - w - 2)
            d.rectangle((x, y - h / 2, x + w, y + h / 2), fill=colour)
            d.text((x + w / 2, y + h * .06), text, font=font, fill="#1d2430", anchor="mm")
    return im
