"""Check one document: every value comes back accept, review or abstain."""
import json
import math
import re
from pathlib import Path

from . import decide
from .place import situate
from .relate import relate

POLICY = Path(__file__).resolve().parent.parent / "eval" / "policy.json"
LIST = ("List every field label printed on this document that has a value or a blank next to it. "
        "One label per line, labels only, no values.")


PLAIN = "What is the {name} on this document? Answer with just the value."


def kind_of(name):
    n = name.lower()
    if re.search(r"\bdate\b|\bdob\b", n):
        return "date"
    if re.search(r"\b(no|number|id|code|gstin|ifsc)\b\.?", n):
        return "id"
    if re.search(r"amount|total|price|charge|fee|tax|gst|rate|rs\b|₹|paid|payable|balance|duty", n):
        return "money"
    if re.search(r"marks|reading|units|quantity|qty|age\b", n):
        return "number"
    return "text"


def find_fields(reader, page, most=20):
    """Ask Patram which fields the document has."""
    names = []
    for line in reader.ask_many(page, [LIST], max_tokens=220)[0].text.splitlines():
        name = re.sub(r"^[\s\-*•\d.)]+", "", line).split(":")[0].strip(" .:|*")
        if 1 < len(name) < 50 and name.lower() not in [n.lower() for n in names]:
            names.append(name)
    return [{"name": n, "type": kind_of(n)} for n in names[:most]]


def score(weights, reading):
    z = weights[0] + sum(w * float(s) for w, s in zip(weights[1:], decide.signals(reading)))
    return 1 / (1 + math.exp(-z))


def check(reader, boxes, image, names=None, target=.02):
    """Returns the checked values and the text boxes found on the page."""
    from .thumb import examine
    policy = json.loads(POLICY.read_text())
    cut = policy["cut"]["Thumbproof"][str(target)]
    page = reader.read(image)
    fields = [{"name": n, "type": kind_of(n)} for n in names] if names else find_fields(reader, page)
    lines, out = boxes(image), []
    rows = [r.dict() for r in examine(reader, image, fields, lines, page)]
    for d, p in zip(rows, reader.ask_many(page, [PLAIN.format(name=f["name"]) for f in fields])):
        d["plain"] = p.text
    for d in situate(relate(rows), lines):
        d["score"] = round(score(policy["weights"], d), 4)
        d["status"] = decide.status(d, d["score"], cut)
        d["why"] = decide.why(d) if d["status"] == "review" else []
        out.append(d)
    return out, lines
