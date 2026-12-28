"""Turning signals into accept / review / abstain, and scoring the trade-off honestly."""
import math

import numpy as np

from .match import is_absent


def signals(r):
    p = min(max(r["prob"], 1e-4), 1 - 1e-4)
    return [math.log(p / (1 - p)), r["thumb"] == "lifted", r["thumb"] == "moved", r["thumb"] == "stuck",
            r["printed"], r["reread_same"], len(r["boxes"]) > 1, r["label"], r["agree"], r["adds"], r["shared"]]


def upper(k, n, alpha=.05):
    """One-sided Clopper-Pearson upper bound on an error rate of k wrong in n."""
    if n == 0 or k >= n:
        return 1.0
    lo, hi = k / n, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        cdf = sum(math.comb(n, i) * mid ** i * (1 - mid) ** (n - i) for i in range(k + 1))
        lo, hi = (mid, hi) if cdf > alpha else (lo, mid)
    return hi


def threshold(scores, correct, target):
    """Loosest score cut on the calibration split whose error bound stays within the target. None: accept nothing."""
    order, best, wrong = np.argsort(-np.asarray(scores)), None, 0
    for i, j in enumerate(order):
        wrong += not correct[j]
        last = i + 1 == len(order) or scores[order[i + 1]] < scores[j]
        if last and upper(wrong, i + 1) <= target:
            best = float(scores[j])
    return best


def curve(scores, correct):
    """(share accepted, share wrong among accepted) at every cut, best score first."""
    order = np.argsort(-np.asarray(scores), kind="stable")
    wrong = np.cumsum([not correct[j] for j in order])
    n = np.arange(1, len(order) + 1)
    return list(zip((n / len(order)).tolist(), (wrong / n).tolist()))


def aurc(scores, correct):
    return float(np.mean([e for _, e in curve(scores, correct)]))


def status(r, score, cut):
    if is_absent(r["answer"]):
        return "abstain"
    return "accept" if cut is not None and score >= cut else "review"
