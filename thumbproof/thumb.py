"""The thumb test, and the two questions around it.

Cover the place an answer was read from and ask the same question again.
  lifted   the answer went away            -> it was being read from there
  moved    a different value came back     -> the page offers a second candidate; a person should look
  stuck    the same answer came back       -> it was not being read from there

The thumb shows where a value came from. It cannot show that the place was the right one: a helpline
number offered as the customer's mobile lifts perfectly. So the value is also pointed at and asked about
(`label`), and read again from a close-up that shows nothing else on the page (`reread`).
"""
import math
import re
from dataclasses import asdict, dataclass, field

from PIL import Image, ImageDraw, ImageFont
from rapidfuzz import fuzz

from .match import is_absent, number, plain, same

ASK = ("What is the {name} on this document? Answer with just the value, exactly as printed. "
       "If it is blank or not on the page, answer: not found.")
SHEET = "Each row starts with a row number in a box. Read the text of every row. Answer with one line per row, as: row number | text"
IS_IT = 'Is "{value}" the {name} on this document? Answer yes or no.'


@dataclass
class Line:
    text: str
    box: tuple      # x0, y0, x1, y1
    tilt: float = 0.0   # slope of the line in radians


class Boxes:
    """Finds where text sits on the page. It only supplies positions; every value comes from Patram."""

    def __init__(self):
        from rapidocr_onnxruntime import RapidOCR
        self.ocr = RapidOCR()

    def __call__(self, image):
        import numpy as np
        out, _ = self.ocr(np.array(image.convert("RGB"))[..., ::-1])
        lines = []
        for quad, text, _ in out or []:
            xs, ys = [p[0] for p in quad], [p[1] for p in quad]
            tilt = math.atan2(quad[1][1] - quad[0][1], quad[1][0] - quad[0][0])
            lines.append(Line(text, (int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))), round(tilt, 4)))
        return lines


def locate(answer, lines, kind="text"):
    """Every box on the page that holds this answer. A value inside a longer line gets its share of the line."""
    want, hits = plain(answer), []
    if not want:
        return hits
    for ln in lines:
        have = plain(ln.text)
        if not have:
            continue
        x0, y0, x1, y1 = ln.box
        if same(answer, ln.text, kind) and len(have) <= len(want) + 3 or (len(want) > 3 and fuzz.ratio(want, have) >= 88):
            hits.append(ln.box)
        elif want in have and (len(want) > 2 or kind == "text"):
            i = have.index(want)
            w = (x1 - x0) / len(have)
            hits.append((int(x0 + i * w - w * .7), y0, int(x0 + (i + len(want)) * w + w * .7), y1))
    return hits


def nearest(answer, lines, floor=55):
    """When no line holds the answer exactly: the closest-looking one, so that it can still be covered and re-read."""
    want = plain(answer)
    best, box = floor, None
    for ln in lines:
        for part in {ln.text, ln.text.split(":")[-1]}:
            score = fuzz.ratio(want, plain(part))
            if score > best:
                best, box = score, ln.box
    return [box] if box else []


def cover(image, boxes, pad=5, ink=(66, 60, 82)):
    im = image.copy()
    d = ImageDraw.Draw(im)
    for x0, y0, x1, y1 in boxes:
        d.rounded_rectangle((x0 - pad, y0 - pad, x1 + pad, y1 + pad), radius=min(14, (y1 - y0) // 2 + pad), fill=ink)
    return im


def crop(image, box, pad=.6):
    x0, y0, x1, y1 = box
    p = int((y1 - y0) * pad) + 4
    im = image.crop((max(0, x0 - p), max(0, y0 - p), min(image.width, x1 + p), min(image.height, y1 + p)))
    k = max(1, min(6, 120 / max(im.height, 1)))
    return im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)


@dataclass
class Reading:
    name: str
    kind: str
    answer: str
    prob: float
    boxes: list = field(default_factory=list)
    printed: bool = False      # a separate box finder sees this same value on the page
    covered: str = ""          # what came back with the thumb on
    thumb: str = "none"        # lifted | moved | stuck | none (no place found to cover)
    reread: str = ""           # what a close-up of just that spot says
    reread_same: bool = False
    label: float = 0.0         # P(yes) that this value is what was asked for
    seconds: float = 0.0

    def dict(self):
        return asdict(self)


def sheet(image, boxes):
    """Close-ups of several places on one numbered sheet, cut away from their labels."""
    cuts = [crop(image, b) for b in boxes]
    cuts = [c.resize((max(1, int(c.width * 58 / c.height)), 58), Image.LANCZOS) for c in cuts]
    im = Image.new("RGB", (max(c.width for c in cuts) + 110, 82 * len(cuts) + 24), "white")
    d, f = ImageDraw.Draw(im), ImageFont.load_default(34)
    for i, c in enumerate(cuts):
        y = 24 + 82 * i
        d.rectangle((14, y, 74, y + 58), outline=0, width=3)
        d.text((44, y + 29), str(i + 1), font=f, fill=0, anchor="mm")
        im.paste(c, (96, y))
    return im


def read_rows(text, n):
    got = {int(a): b.strip() for a, b in re.findall(r"^\W*(\d{1,2})\s*[|:.)\]]\s*(.*)$", text, re.M)}
    return [got.get(i + 1, "") for i in range(n)]


def examine(reader, image, fields, lines, page=None, groups=2):
    """Ask; cover and ask again; point and ask; read the close-ups. `fields`: [{name, type}].

    Answers are covered in `groups` photographs per page, so neighbouring values stay visible for context.
    """
    page = page or reader.read(image)
    asks = [ASK.format(name=f["name"]) for f in fields]
    out = [Reading(f["name"], f["type"], a.text, a.min_prob, seconds=a.seconds)
           for f, a in zip(fields, reader.ask_many(page, asks))]
    for r in out:
        if not is_absent(r.answer):
            r.boxes = locate(r.answer, lines, r.kind)
            r.printed = bool(r.boxes)
            r.boxes = r.boxes or nearest(r.answer, lines)
    said = [i for i, r in enumerate(out) if not is_absent(r.answer)]
    if said:
        for i, p in zip(said, reader.yes(page, [IS_IT.format(value=out[i].answer, name=out[i].name) for i in said])):
            out[i].label = p
    placed = [i for i in said if out[i].boxes]
    for g in range(groups):
        part = placed[g::groups]
        if part:
            hidden = reader.read(cover(image, [b for i in part for b in out[i].boxes]))
            for i, b in zip(part, reader.ask_many(hidden, [asks[i] for i in part])):
                r = out[i]
                r.covered = b.text
                r.thumb = "lifted" if is_absent(b.text) else "stuck" if same(r.answer, b.text, r.kind) else "moved"
    for s in range(0, len(placed), 8):
        part = placed[s:s + 8]
        seen = reader.read(sheet(image, [out[i].boxes[0] for i in part]))
        text = reader.ask_many(seen, [SHEET], max_tokens=30 * len(part))[0].text
        for i, t in zip(part, read_rows(text, len(part))):
            out[i].reread, out[i].reread_same = t, same(out[i].answer, t, out[i].kind)
    return out
