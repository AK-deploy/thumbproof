"""Draw the trade-off as an SVG: share of answers accepted against share of those that are wrong. No plotting package.

  python eval/figures.py          test pages with the frozen policy -> docs/tradeoff.svg
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))
import report
from thumbproof import decide

W, H, L, R, T, B = 760, 430, 62, 24, 66, 52
STYLE = {"Thumbproof": ("#5a35a0", 3.5, ""), "Token confidence": ("#d9730d", 2.2, ""), "Two prompts agree": ("#0f9d78", 2.2, "7 4")}
SAYS = {"Thumbproof": "Thumbproof", "Token confidence": "Patram's own confidence", "Two prompts agree": "Confidence, asked twice"}


def draw(split="test", sets=("stress", "cord", "sroie"), top=None, W=W, H=H, lines=tuple(STYLE), legend=L + 128):
    """`W`, `H`, `lines` and `legend` make a smaller drawing for the printed write-up."""
    rows = [r for r in report.load(split, sets) if r["said"]]
    ok = [r["ok"] for r in rows]
    if split == "test":
        policy = json.loads((ROOT / "eval" / "policy.json").read_text())
        ours = report.Logistic(policy["weights"])([decide.signals(r) for r in rows])
        cut = policy["cut"]["Thumbproof"]
    else:
        ours = report.held_out(rows)
        cut = {str(t): decide.threshold(ours, ok, t) for t in report.TARGETS}
    scores = {**report.simple(rows), "Thumbproof": ours}
    curves = {m: [(a, e) for a, e in decide.curve(scores[m], ok) if a >= .3] for m in lines}
    all_wrong = 1 - sum(ok) / len(ok)
    top = top or max(all_wrong * 1.12, .02)
    step = next(s for s in (.005, .01, .02, .05, .1) if top / s <= 6)
    X = lambda a: L + (a - .3) / .7 * (W - L - R)
    Y = lambda e: T + (1 - min(e, top) / top) * (H - T - B)
    text = lambda x, y, t, more="": f'<text x="{x:.1f}" y="{y:.1f}" {more}>{t}</text>'
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Anek Latin, Helvetica, Arial, sans-serif" font-size="14" fill="#1d2430">',
           f'<rect width="{W}" height="{H}" fill="#fff"/>']
    k = 0
    while k * step <= top:
        y = Y(k * step)
        out += [f'<path d="M{L} {y:.1f}H{W - R}" stroke="{"#9aa2ad" if k == 0 else "#e6e8eb"}"/>',
                text(L - 8, y + 5, f"{k * step:.1%}" if step < .01 else f"{k * step:.0%}", 'text-anchor="end" fill="#5a6270"')]
        k += 1
    for a in (.3, .4, .5, .6, .7, .8, .9, 1):
        out.append(text(X(a), H - B + 20, f"{a:.0%}", 'text-anchor="middle" fill="#5a6270"'))
    out += [text((L + W - R) / 2, H - 8, "answers accepted without a person", 'text-anchor="middle"'),
            text(L - 48, T - 14, "wrong among them")]
    x = legend
    for m in lines:
        c, w, dash = STYLE[m]
        out += [f'<path d="M{x} {T - 47}h26" stroke="{c}" stroke-width="{w}" stroke-dasharray="{dash}"/>', text(x + 33, T - 42, SAYS[m])]
        x += 60 + 7.4 * len(SAYS[m])
    for m in reversed(lines):
        c, w, dash = STYLE[m]
        d = "M" + "L".join(f"{X(a):.1f} {Y(e):.1f}" for a, e in curves[m])
        out.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{w}" stroke-dasharray="{dash}" stroke-linejoin="round"/>')
    for t in cut:
        kept = [o for s, o in zip(ours, ok) if cut[t] is not None and s >= cut[t]]
        if kept:
            a, e = len(kept) / len(ok), kept.count(False) / len(kept)
            out += [f'<circle cx="{X(a):.1f}" cy="{Y(e):.1f}" r="7" fill="#5a35a0" stroke="#fff" stroke-width="2"/>',
                    text(X(a) - 12, Y(e) - 12, f"{a:.0%} accepted, {e:.1%} wrong", 'text-anchor="end" font-weight="600" paint-order="stroke" stroke="#fff" stroke-width="5"')]
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "tradeoff.svg").write_text(draw())
    print("wrote docs/tradeoff.svg")
