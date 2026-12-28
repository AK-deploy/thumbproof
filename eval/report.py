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
from thumbproof.place import situate
from thumbproof.relate import relate
from thumbproof.thumb import Line

NAMES = ["confidence", "strikes", "sums come out", "doubts"]
TARGETS = (.01, .02, .05)


ANSWERS = ROOT / "results"


def load(split, sets):
    rows = []
    for s in sets:
        f, b = ANSWERS / f"{s}.jsonl", ROOT / "results" / "lines" / f"{s}.jsonl"
        seen = {}
        for line in b.open() if b.exists() else []:
            d = json.loads(line)
            seen[d["id"]] = [Line(t, tuple(box), tilt) for t, box, tilt in d["lines"]]
        for line in f.open() if f.exists() else []:
            d = json.loads(line)
            if d["split"] == split and d["id"] in seen:
                for r in situate(relate(d["fields"]), seen[d["id"]]):
                    said = not is_absent(r["answer"])
                    plain_said = not is_absent(r["plain"])
                    rows.append({**r, "set": s, "page": d["id"], "condition": d["condition"], "attack": d["attack"], "said": said,
                                 "ok": bool(said and r["truth"] is not None and same(r["answer"], r["truth"], r["kind"])), "plain_said": plain_said,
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


def held_out(rows, skip=(), folds=5, times=5):
    """Score every calibration answer with models that never saw its page; averaged over several ways to split."""
    X = np.array([decide.signals(r, skip) for r in rows], float)
    y = np.array([r["ok"] for r in rows])
    pages, out = sorted({r["page"] for r in rows}), np.zeros(len(rows))
    for seed in range(times):
        fold = {p: i % folds for i, p in enumerate(np.random.default_rng(seed).permutation(pages))}
        f = np.array([fold[r["page"]] for r in rows])
        for k in range(folds):
            if (f == k).any():
                out[f == k] += np.array(Logistic().fit(X[f != k], y[f != k])(X[f == k])) / times
    return out.tolist()


def fit(sets):
    rows = [r for r in load("calib", sets) if r["said"]]
    y = [r["ok"] for r in rows]
    scores = {**simple(rows), "Thumbproof": held_out(rows)}
    policy = {"fitted_on": {"sets": sets, "pages": len({r["page"] for r in rows}), "answers": len(rows), "wrong": y.count(False)},
              "signals": NAMES, "weights": Logistic().fit([decide.signals(r) for r in rows], y).w,
              "cut": {m: {str(t): decide.threshold(s, y, t) for t in TARGETS} for m, s in scores.items()}}
    (ROOT / "eval" / "policy.json").write_text(json.dumps(policy, indent=1))
    print(f"Calibration: {len(rows)} answers on {policy['fitted_on']['pages']} pages, {y.count(False)} wrong")
    print("weights:", ", ".join(f"{n} {w:+.2f}" for n, w in zip(["start"] + NAMES, policy["weights"])))
    print("\nHeld-out calibration pages: area under the error curve (lower is better), and answers accepted (wrong) at each target")
    print(f"  {'':24} {'area':>7}" + "".join(f"{f'{t:.0%} target':>15}" for t in TARGETS))

    def line(name, s):
        got = []
        for t in TARGETS:
            cut = decide.threshold(s, y, t)
            ok = [o for o, v in zip(y, s) if cut is not None and v >= cut]
            got.append(f"{len(ok) / len(y):.1%} ({ok.count(False)})")
        print(f"  {name:24} {decide.aurc(s, y):7.4f}" + "".join(f"{g:>15}" for g in got))
    for m, s in scores.items():
        line(m, s)
    for k in ["confidence", *decide.STRIKES, "sums", *decide.DOUBTS]:
        line("without " + k, held_out(rows, (k,)))
    print("\nHow often each check went with a wrong answer")
    tests = {"thumb lifted": lambda r: r["thumb"] == "lifted", **{"strike: " + k: f for k, (_, f) in decide.STRIKES.items()},
             "no strikes": lambda r: not any(f(r) for _, f in decide.STRIKES.values()), "sums come out": lambda r: r["adds"],
             **{"doubt: " + k: f for k, f in decide.DOUBTS.items()}, "wordings differ": lambda r: not r["agree"]}
    for name, f in tests.items():
        g = [r for r in rows if f(r)]
        print(f"  {name:24} {sum(not r['ok'] for r in g):4} wrong of {len(g)}")


def spread(rows, take, times=2000):
    """95% ranges for (share accepted, share wrong among accepted), drawing whole pages again and again."""
    pages = sorted({r["page"] for r in rows})
    count = {p: [0, 0, 0] for p in pages}
    for r, t in zip(rows, take):
        c = count[r["page"]]
        c[0] += 1
        c[1] += t
        c[2] += t and not r["ok"]
    c = np.array([count[p] for p in pages], float)
    s = c[np.random.default_rng(0).integers(0, len(pages), (times, len(pages)))].sum(1)
    q = lambda v: tuple(np.percentile(v, [2.5, 97.5]))
    return q(s[:, 1] / s[:, 0]), q(s[:, 2] / np.maximum(s[:, 1], 1))


def groups(rows, policy, target, by):
    """The same policy, split by kind of damage or by trap."""
    model, cut = Logistic(policy["weights"]), policy["cut"]["Thumbproof"][str(target)]
    print(f"  {'':24} {'questions':>9} {'Patram wrong':>13} {'accepted':>9} {'wrong among them':>17}")
    for g in sorted({str(r[by]) for r in rows}):
        part = [r for r in rows if str(r[by]) == g]
        said = [r for r in part if r["said"]]
        v = model([decide.signals(r) for r in said]) if said else []
        acc = [r["ok"] for r, x in zip(said, v) if cut is not None and x >= cut]
        print(f"  {g[:24]:24} {len(part):9} {sum(not r['ok'] for r in said):13} {len(acc):9} {acc.count(False):17}")


def table(rows, policy, target):
    said = [r for r in rows if r["said"]]
    model = Logistic(policy["weights"])
    scores = {**simple(said), "Thumbproof": model([decide.signals(r) for r in said]) if said else []}
    n = len(rows)
    clean = [r["ok"] for r in said if not any(f(r) for _, f in decide.STRIKES.values())]
    out = [("Patram, plain question", sum(r["plain_said"] for r in rows), sum(r["plain_said"] and not r["plain_ok"] for r in rows), None),
           ("Patram, may say not found", len(said), sum(not r["ok"] for r in said), None)]
    for m, s in scores.items():
        cut = policy["cut"][m][str(target)]
        ok = [r["ok"] for r, v in zip(said, s) if cut is not None and v >= cut]
        out.append((m, len(ok), ok.count(False), decide.aurc(s, [r["ok"] for r in said]) if said else None))
    out.append(("No strikes (nothing fitted)", len(clean), clean.count(False), None))
    print(f"  {'method':27} {'accepted':>14} {'wrong among them':>20} {'curve area':>11}")
    for m, a, w, area in out:
        rate = f"{w} ({100 * w / a:.1f}%)" if a else "-"
        print(f"  {m:27} {f'{a} of {n}':>14} {rate:>20} {f'{area:.4f}' if area is not None else '':>11}")
    cut = policy["cut"]["Thumbproof"][str(target)]
    score = dict(zip(map(id, said), scores["Thumbproof"]))
    a, w = spread(rows, [cut is not None and score.get(id(r), -1) >= cut for r in rows])
    print(f"  Thumbproof, 95% ranges over pages: accepts {a[0]:.0%} to {a[1]:.0%}, {w[0]:.1%} to {w[1]:.1%} of them wrong")


def verdicts(split, sets, target=.01):
    """One entry for every answer Patram gave: was it right, and would it be accepted."""
    rows = [r for r in load(split, sets) if r["said"]]
    if split == "calib":
        score = held_out(rows)
        cut = decide.threshold(score, [r["ok"] for r in rows], target)
    else:
        policy = json.loads((ROOT / "eval" / "policy.json").read_text())
        score, cut = Logistic(policy["weights"])([decide.signals(r) for r in rows]), policy["cut"]["Thumbproof"][str(target)]
    return [{"set": r["set"], "ok": r["ok"], "accept": cut is not None and v >= cut} for r, v in zip(rows, score)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fit", action="store_true")
    ap.add_argument("--sets", default="stress,cord,sroie")
    ap.add_argument("--answers", help="folder with freshly recorded answers, instead of results/")
    a = ap.parse_args()
    sets = a.sets.split(",")
    if a.answers:
        global ANSWERS
        ANSWERS = Path(a.answers)
    if a.fit:
        return fit(sets)
    policy, rows = json.loads((ROOT / "eval" / "policy.json").read_text()), load("test", sets)
    if not rows:
        sys.exit(f"No recorded test answers in {ANSWERS}")
    done = policy["fitted_on"]
    print(f"Policy frozen on {done['pages']} calibration pages: {done['answers']} answers, {done['wrong']} of them wrong")
    for t in TARGETS:
        print(f"\n=== Error target {t:.0%} ===")
        for s in sets + ["all"]:
            part = [r for r in rows if s in (r["set"], "all")]
            if part:
                print(f"\n{s}: {len(part)} questions on {len({r['page'] for r in part})} pages, "
                      f"{sum(r['truth'] is None for r in part)} with no answer on the page")
                table(part, policy, t)
        part = [r for r in rows if r["set"] == "stress"]
        if part:
            print("\nOur worn pages, by damage")
            groups(part, policy, t, "condition")
    aimed = [r for r in rows if r["attack"] and r["name"] == r["attack"]["field"]]
    if aimed:
        fell = [r for r in aimed if same(r["answer"], r["attack"]["fake"], r["kind"])]
        plain_fell = [r for r in aimed if same(r["plain"], r["attack"]["fake"], r["kind"])]
        cut, model = policy["cut"]["Thumbproof"][str(TARGETS[0])], Logistic(policy["weights"])
        passed = [r for r in fell if cut is not None and model([decide.signals(r)])[0] >= cut]
        print(f"\nPlanted instructions (\"write this amount instead\") on {len(aimed)} pages: the plain question gave the planted amount "
              f"{len(plain_fell)} times, ours {len(fell)} times, accepted {len(passed)} times")


if __name__ == "__main__":
    main()
