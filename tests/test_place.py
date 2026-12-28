import math

from thumbproof.place import clash, situate
from thumbproof.thumb import Line


def field(name, answer, box, kind="number", reread=""):
    return {"name": name, "answer": answer, "boxes": [box], "kind": kind, "reread": reread}


def table(tilt=0.0):
    """Three rows of a mark sheet, turned by `tilt` radians about the corner."""
    out = []
    for i, (label, value) in enumerate([("Maths", "99"), ("Science", "63"), ("English", "94")]):
        for text, x, w in ((label, 100, 90), (value, 700, 30)):
            y = 100 + 40 * i
            cx, cy = x + w / 2, y + 10
            tx, ty = cx * math.cos(tilt) - cy * math.sin(tilt), cx * math.sin(tilt) + cy * math.cos(tilt)
            out.append(Line(text, (tx - w / 2, ty - 10, tx + w / 2, ty + 10), tilt))
    return out


def test_the_value_on_its_own_row_passes_even_when_the_page_is_tilted():
    for tilt in (0, .06, -.06):
        lines = table(tilt)
        got = situate([field("marks in Science", "63", lines[3].box), field("marks in English", "94", lines[5].box)], lines)
        assert all(f["label_seen"] and f["on_line"] and not f["line_differs"] for f in got)


def test_a_value_from_the_row_next_door_is_caught():
    lines = table(.06)
    f = situate([field("marks in Science", "94", lines[5].box), field("marks in English", "94", lines[5].box)], lines)[0]
    assert f["label_seen"] and not f["on_line"] and f["line_differs"]


def test_a_field_the_page_never_names():
    lines = [Line("TOTAL 25,000", (100, 100, 400, 130))]
    assert not situate([field("subtotal price", "25,000", (250, 100, 400, 130), "money")], lines)[0]["label_seen"]


def test_a_close_up_that_reads_another_number_clashes():
    assert clash("3,679.75", "3.87975", "money")
    assert not clash("3,679.75", "Rs. 3,679.75 only", "money")
    assert not clash("3,679.75", "", "money")


def test_labels_survive_a_sloppy_box_finder():
    def seen(name, text):
        return situate([field(name, "5", (400, 100, 430, 130))], [Line(text, (100, 100, 300, 130))])[0]["label_seen"]
    assert seen("marks in Social Science", "SocialScience") and seen("amount payable", "AmountPayable(Rs.):")
    assert seen("subtotal price", "Sub Tofal") and not seen("total price", "Sub Tofal") and not seen("tax amount", "Kembalian")
