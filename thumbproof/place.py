"""Is the value on the line that carries its name? Geometry over the box finder's output; no model.

A tilted table is where a reader slips by one row: the number is real, the thumb lifts, the close-up agrees,
and it still belongs to the row next door. So: straighten the page, find the words that name the field, and
look along that line.
"""
import math
import re
from statistics import median

from rapidfuzz import fuzz

from .match import is_absent, number, plain, same

SKIP = {"of", "the", "in", "and", "a", "to", "is", "on", "for", "per"}
WEAK = {"price", "amount", "number", "name", "paid", "given", "value", "marks", "kg"}
ALSO = {"number": {"no", "num", "id"}, "total": {"jumlah"}, "tax": {"pb1", "ppn", "pajak", "gst", "vat", "sst"}, "cash": {"tunai"},
        "change": {"kembali", "kembalian"}, "quantity": {"qty"}, "mathematics": {"maths", "math"}, "date": {"dated", "dt"}}


def words(text):
    return re.findall(r"[a-z0-9]+", re.sub(r"\bsub[\s\-.]*t[o0][a-z]a[l1i]", "subtotal", text.lower()))


def has(word, have):
    """Does a line carry this word? The box finder drops spaces and slips on letters, so look inside as well."""
    if any(h == word or h in ALSO.get(word, ()) for h in have):
        return True
    run = "".join(h for h in have if not (word == "total" and h == "subtotal"))
    return len(word) > 3 and (word in run or (len(word) > 4 and len(run) >= len(word) and fuzz.partial_ratio(word, run) >= 80))


def named(field, others, lines):
    """[(how well it names the field 0..1, line)], best first. A word that several fields share counts for less."""
    want = [w for w in words(field) if w not in SKIP]
    share = {w: (.4 if w in WEAK else 1) / sum(w in words(o) for o in others) for w in want}
    all_, out = sum(share.values()) or 1, []
    for ln in lines:
        have = words(ln.text)
        got = sum(s for w, s in share.items() if has(w, have))
        if got:
            letters = [h for h in have if not h.isdigit()]
            out.append((got / all_ - .02 * max(0, len(letters) - len(want)), ln))
    return sorted(out, key=lambda x: -x[0])


def straight(lines):
    """Turns page points so that text runs level."""
    long = [ln.tilt for ln in lines if ln.box[2] - ln.box[0] > 3 * (ln.box[3] - ln.box[1]) * .6 and abs(ln.tilt) < .5]
    t = median(long) if long else 0
    return lambda box: ((box[0] + box[2]) / 2 * math.cos(t) + (box[1] + box[3]) / 2 * math.sin(t),
                        (box[1] + box[3]) / 2 * math.cos(t) - (box[0] + box[2]) / 2 * math.sin(t))


def tall(ln):
    """Height of the letters, not of the box around a tilted line."""
    x0, y0, x1, y1 = ln.box
    return max(8, (y1 - y0) - abs(math.tan(ln.tilt)) * (x1 - x0))


def digits(text):
    return re.sub(r"\D", "", text)


def clash(answer, other, kind):
    """The other reading looks like the same thing and yet differs."""
    if same(answer, other, kind) or is_absent(other):
        return False
    a, b = (digits(answer), digits(other)) if kind != "text" and digits(answer) else (plain(answer), plain(other))
    return bool(a and b) and a not in b and abs(len(a) - len(b)) <= 2 and fuzz.ratio(a, b) >= 50


def situate(fields, lines):
    """Adds to every field: `label_seen`, `on_line` (value on its label's line, or right below it),
    `line_differs` (that line holds another value of the same kind and not this one), `clash` (the close-up
    read a different value), `loose` (an amount with gaps between its digits)."""
    level, names = straight(lines), [f["name"] for f in fields]
    spots = [(level(ln.box), tall(ln), ln) for ln in lines]
    for f in fields:
        f["label_seen"] = f["on_line"] = f["line_differs"] = False
        f["clash"] = bool(f["reread"]) and clash(f["answer"], f["reread"], f["kind"])
        f["loose"] = f["kind"] == "money" and bool(re.search(r"\d\s+\d", f["answer"]))
        if is_absent(f["answer"]):
            continue
        found = named(f["name"], names, lines)
        if not found or found[0][0] < .5:
            continue
        f["label_seen"], other = True, False
        for score, ln in found:
            if score < found[0][0] - .03:
                break
            (lx, ly), h = level(ln.box), tall(ln)
            if same(f["answer"], ln.text.split(":")[-1], f["kind"]) or (len(plain(f["answer"])) > 2 and plain(f["answer"]) in plain(ln.text)):
                f["on_line"] = True
            for b in list(f["boxes"]):
                x, y = level(b)
                row = abs(y - ly) < .75 * max(h, 10) and x > lx
                under = 0 < y - ly < 3 * h and b[0] < ln.box[2] and b[2] > ln.box[0]
                f["on_line"] |= row or under
                if row or under:        # the place to stamp
                    f["boxes"] = [b] + [o for o in f["boxes"] if o != b]
            for (x, y), _, o in spots:
                if o is not ln and abs(y - ly) < .6 * max(h, 10) and x > lx and f["kind"] in ("money", "number", "id", "date") and digits(o.text):
                    other |= not same(f["answer"], o.text, f["kind"]) and plain(f["answer"]) not in plain(o.text)
        f["line_differs"] = other and not f["on_line"]
    return fields
