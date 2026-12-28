import importlib.util
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location("report", Path(__file__).parent.parent / "eval" / "report.py")
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


def test_logistic_finds_the_signal_that_matters():
    r = np.random.default_rng(1)
    X = r.random((600, 2))
    y = X[:, 0] + r.normal(0, .15, 600) > .5
    m = report.Logistic().fit(X, y)
    assert m.w[1] > 5 * abs(m.w[2])
    assert np.mean((np.array(m(X)) > .5) == y) > .8


def test_held_out_scores_do_not_leak_a_page_into_its_own_model():
    # Labels are pure noise that is constant within a page: a leak would let pages predict themselves.
    r = np.random.default_rng(2)
    rows = [{"page": f"p{p}", "ok": bool(p % 2), "prob": float(r.random()), "kind": "money", "thumb": "lifted", "printed": True,
             "reread_same": True, "boxes": [1], "label": .5, "agree": True, "adds": False, "shared": False, "label_seen": True, "on_line": True, "line_differs": False, "clash": False, "loose": False} for p in range(60) for _ in range(5)]
    s = np.array(report.held_out(rows))
    y = np.array([x["ok"] for x in rows])
    assert abs(s[y].mean() - s[~y].mean()) < .06
