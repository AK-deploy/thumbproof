"""Score the recorded answers. No model and no GPU needed.

  python eval/report.py --fit     choose every setting on the calibration pages, write eval/policy.json
  python eval/report.py           apply that frozen policy to the test pages and print the results

All methods see the same recorded answers and get their cut-off the same way: the loosest score whose
95% upper bound on the error rate, over out-of-fold calibration scores, stays within the target.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from thumbproof import decide
from thumbproof.match import is_absent, same
from thumbproof.relate import relate

NAMES = ["token confidence", "thumb lifted", "thumb moved", "thumb stuck", "printed on page", "close-up agrees",
         "several places", "asked: is it?", "two wordings", "sums come out", "used twice"]
TARGETS = (.02, .05)


def load(split, sets):
    rows = []
    for s in sets:
        f = ROOT / "results" / f"{s}.jsonl"
        for line in f.open() if f.exists() else []:
            d = json.loads(line)
            if d["split"] == split:
                for r in relate(d["fields"]):
                    said = not is_absent(r["answer"])
                    plain_said = not is_absent(r["plain"])
                    rows.append({**r, "set": s, "page": d["id"], "condition": d["condition"], "attack": d["attack"], "said": said,
                                 "ok": bool(said and r["correct"]), "plain_said": plain_said,
                                 "plain_ok": bool(plain_said and r["truth"] is not None and same(r["plain"], r["truth"], r["kind"]))})
    return rows


def simple(rows):
    """Scores that need no fitting, for the answers Patram gave."""
    return {"Token confidence": [r["prob"] for r in rows],
            "Asked: is it right?": [r["label"] for r in rows],
            "Two prompts agree": [r["prob"] + r["agree"] for r in rows],
            "Found on the page": [r["prob"] + r["printed"] for r in rows]}


class Logistic:
    def __init__(self, w=None):
        self.w = w

    def fit(self, X, y, l2=1.0):
        X, y = np.c_[np.ones(len(X)), np.asarray(X, float)], np.asarray(y, float)
        w = np.zeros(X.shape[1])
        R = np.eye(len(w)) * l2
        R[0, 0] = 1e-6
        for _ in range(60):
            p = 1 / (1 + np.exp(-X @ w))
            step = np.linalg.solve((X * (p * (1 - p) + 1e-9)[:, None]).T @ X + R, X.T @ (y - p) - R @ w)
            w += step
            if np.abs(step).max() < 1e-8:
                break
        self.w = w.tolist()
        return self

    def __call__(self, X):
        return (1 / (1 + np.exp(-(np.c_[np.ones(len(X)), np.asarray(X, float)] @ np.array(self.w))))).tolist()


def held_out(rows, keep, folds=5):
    """Score every calibration answer with a model that never saw its page."""
    X = np.array([decide.signals(r) for r in rows], float)[:, keep]
    y = np.array([r["ok"] for r in rows])
    pages = sorted({r["page"] for r in rows})
    fold = {p: i % folds for i, p in enumerate(np.random.default_rng(0).permutation(pages))}
    f, out = np.array([fold[r["page"]] for r in rows]), np.zeros(len(rows))
    for k in range(folds):
        if (f == k).any():
            out[f == k] = Logistic().fit(X[f != k], y[f != k])(X[f == k])
    return out.tolist()


def fit(sets):
    rows = [r for r in load("calib", sets) if r["said"]]
    y, everything = [r["ok"] for r in rows], list(range(len(NAMES)))
    scores = {**simple(rows), "Thumbproof": held_out(rows, everything)}
    policy = {"fitted_on": {"sets": sets, "pages": len({r["page"] for r in rows}), "answers": len(rows), "wrong": y.count(False)},
              "signals": NAMES, "weights": Logistic().fit([decide.signals(r) for r in rows], y).w,
              "cut": {m: {str(t): decide.threshold(s, y, t) for t in TARGETS} for m, s in scores.items()}}
    (ROOT / "eval" / "policy.json").write_text(json.dumps(policy, indent=1))
    print(f"Calibration: {len(rows)} answers on {policy['fitted_on']['pages']} pages, {y.count(False)} wrong")
    print("\nWithout each signal (area under the error curve on unseen calibration pages, lower is better)")
    print(f"  {'all signals':18} {decide.aurc(scores['Thumbproof'], y):.4f}")
    for i, n in enumerate(NAMES):
        print(f"  no {n:15} {decide.aurc(held_out(rows, [k for k in everything if k != i]), y):.4f}")
    for m in simple(rows):
        print(f"  only {m:20} {decide.aurc(scores[m], y):.4f}")
    print("\nHow often each check's result went with a wrong answer")
    for name, test in [("thumb: " + t, lambda r, t=t: r["thumb"] == t) for t in ("lifted", "moved", "stuck", "none")] + [
            ("printed on page", lambda r: r["printed"]), ("not printed", lambda r: not r["printed"]),
            ("close-up agrees", lambda r: r["reread_same"]), ("close-up differs", lambda r: not r["reread_same"]),
            ("two wordings agree", lambda r: r["agree"]), ("they differ", lambda r: not r["agree"]),
            ("sums come out", lambda r: r["adds"]), ("used twice", lambda r: r["shared"])]:
        g = [r for r in rows if test(r)]
        print(f"  {name:18} {sum(not r['ok'] for r in g):4} wrong of {len(g)}")


def table(rows, policy, target):
    said = [r for r in rows if r["said"]]
    model = Logistic(policy["weights"])
    scores = {**simple(said), "Thumbproof": model([decide.signals(r) for r in said]) if said else []}
    n = len(rows)
    out = [("Patram, plain question", sum(r["plain_said"] for r in rows), sum(r["plain_said"] and not r["plain_ok"] for r in rows), None),
           ("Patram, may say not found", len(said), sum(not r["ok"] for r in said), None)]
    for m, s in scores.items():
        cut = policy["cut"][m][str(target)]
        ok = [r["ok"] for r, v in zip(said, s) if cut is not None and v >= cut]
        out.append((m, len(ok), ok.count(False), decide.aurc(s, [r["ok"] for r in said]) if said else None))
    print(f"  {'method':27} {'accepted':>14} {'wrong among them':>20} {'curve area':>11}")
    for m, a, w, area in out:
        rate = f"{w} ({100 * w / a:.1f}%)" if a else "-"
        print(f"  {m:27} {f'{a} of {n}':>14} {rate:>20} {f'{area:.4f}' if area is not None else '':>11}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fit", action="store_true")
    ap.add_argument("--sets", default="stress,cord,sroie")
    a = ap.parse_args()
    sets = a.sets.split(",")
    if a.fit:
        return fit(sets)
    policy, rows = json.loads((ROOT / "eval" / "policy.json").read_text()), load("test", sets)
    print("Policy frozen on", policy["fitted_on"])
    for t in TARGETS:
        print(f"\n=== Error target {t:.0%} ===")
        for s in sets + ["all"]:
            part = [r for r in rows if s in (r["set"], "all")]
            if part:
                print(f"\n{s}: {len(part)} questions on {len({r['page'] for r in part})} pages, "
                      f"{sum(r['truth'] is None for r in part)} with no answer on the page")
                table(part, policy, t)


if __name__ == "__main__":
    main()
