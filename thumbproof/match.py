"""Comparing answers: the same value written two ways counts as the same."""
import re
from datetime import datetime

NOT_FOUND = re.compile(r"(not (found|visible|present|given|available|provided|mentioned|specified|legible|readable|shown|stated|clear|in the)|"
                       r"i don.?t know|cannot|can.?t|unable|unclear|illegible|unreadable|no .{0,30}(is|was|given|provided|listed|shown)|^none$|^n/?a$|^null$|^blank$|^-+$|^$)", re.I)


def is_absent(text):
    return bool(NOT_FOUND.search(text.strip().strip(".\"'")))


def number(text):
    m = re.findall(r"-?\d[\d,. ]*", text)
    if not m:
        return None
    s = max(m, key=len).strip().rstrip(".,").replace(" ", "")
    if re.search(r"[.,]\d{1,2}$", s):
        head, dec = re.split(r"[.,](?=\d{1,2}$)", s)
        s = re.sub(r"[.,]", "", head) + "." + dec
    else:
        s = re.sub(r"[.,]", "", s)
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def date(text):
    t = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text.strip())
    m = re.search(r"\d{1,4}[/.\- ](\d{1,2}|[A-Za-z]{3,9})[/.\- ,]+\d{2,4}|[A-Za-z]{3,9} \d{1,2},? \d{4}", t)
    if not m:
        return None
    s = re.sub(r"[/.\- ,]+", "-", m.group(0))
    for f in ("%d-%m-%Y", "%d-%m-%y", "%Y-%m-%d", "%d-%b-%Y", "%d-%B-%Y", "%d-%b-%y", "%b-%d-%Y", "%B-%d-%Y", "%m-%d-%Y"):
        try:
            return datetime.strptime(s, f).date().isoformat()
        except ValueError:
            pass
    return None


def plain(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def bare(text):
    """A company name without the registration number printed in brackets after it."""
    return plain(re.sub(r"\s*\([^()]*\d[^()]*\)?\s*$", "", text)) or plain(text)


def same(a, b, kind="text"):
    if a is None or b is None or is_absent(a) or is_absent(b):
        return False
    if kind in ("money", "number"):
        x, y = number(a), number(b)
        return x is not None and x == y
    if kind == "date":
        x, y = date(a), date(b)
        return x == y if x and y else plain(a) == plain(b)
    return plain(a) != "" and (plain(a) == plain(b) or (kind == "text" and bare(a) == bare(b)))
