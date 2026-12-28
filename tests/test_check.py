from thumbproof import decide
from thumbproof.check import find_fields, kind_of, score


def test_field_kinds():
    assert [kind_of(n) for n in ("Bill Date", "Consumer No.", "Amount Payable (Rs.)", "Present Reading", "Consumer Name")] == [
        "date", "id", "money", "number", "text"]


def test_labels_are_cleaned_and_not_repeated():
    class Reader:
        def ask_many(self, page, prompts, max_tokens):
            return [type("A", (), {"text": "1. Consumer Name: Sunita\n- Bill Date\n* bill date\n\nx\nAmount Payable (Rs.):"})]
    assert [f["name"] for f in find_fields(Reader(), None)] == ["Consumer Name", "Bill Date", "Amount Payable (Rs.)"]


def test_a_better_reading_scores_higher():
    w = [0, 1, -1, 1, -1]
    good = {"prob": .9, "kind": "money", "thumb": "lifted", "printed": True, "reread_same": True, "boxes": [1], "label": 1, "agree": True, "adds": True, "shared": False, "label_seen": True, "on_line": True, "line_differs": False, "clash": False, "loose": False}
    assert score(w, good) > score(w, {**good, "thumb": "stuck", "printed": False})
    assert decide.why({**good, "thumb": "stuck"}) == ["still said when covered"] and decide.why(good) == ["low confidence"]
