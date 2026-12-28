"""Checks between the values of one page. They need no model."""
from itertools import combinations

from .match import is_absent, number, same


def relate(fields):
    """Adds to every field: `adds` (it takes part in a sum that comes out), `shared` (one printed number was given
    as the answer to more questions than there are places it is printed), `agree` (a second wording got the same)."""
    vals = [None if is_absent(f["answer"]) or f["kind"] not in ("money", "number") else number(f["answer"]) for f in fields]
    adds = set()
    for n in (2, 3):
        for part in combinations([i for i, v in enumerate(vals) if v], n):
            total = round(sum(vals[i] for i in part), 2)
            for j, v in enumerate(vals):
                if j not in part and v and abs(v - total) < .005:
                    adds.update(part + (j,))
    for i, f in enumerate(fields):
        twins = 0 if is_absent(f["answer"]) else sum(same(f["answer"], g["answer"], f["kind"]) for j, g in enumerate(fields) if j != i)
        f["adds"] = i in adds
        f["shared"] = twins >= max(1, len(f["boxes"]))
        f["agree"] = same(f["answer"], f["plain"], f["kind"])
    return fields
