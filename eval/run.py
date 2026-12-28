"""Run Patram over a labelled set and record every raw answer. Safe to stop and start again.

  python eval/run.py data/stress --split calib [--budget 80] [--only skew]

Appends one JSON line per page to results/<set>.jsonl. Scoring is separate (eval/report.py) and needs no model.
"""
import argparse
import random
import re
import subprocess
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image

from thumbproof.check import PLAIN
from thumbproof.match import same
from thumbproof.thumb import Boxes, examine



def free_memory():
    """Percent of memory free on a Mac; 100 where the tool is missing."""
    try:
        return int(re.search(r"(\d+)%", subprocess.run(["memory_pressure"], capture_output=True, text=True).stdout.split("percentage")[1]).group(1))
    except (OSError, IndexError, AttributeError):
        return 100


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--split", default="calib")
    ap.add_argument("--only", help="comma-separated parts of page ids, run in this order")
    ap.add_argument("--budget", type=float, default=1e9)
    ap.add_argument("--crops", type=int, default=8)
    ap.add_argument("--min-free", type=int, default=0, help="stop cleanly when free memory falls below this percent")
    ap.add_argument("--reverse", action="store_true", help="start from the last page, to share a set between two machines")
    ap.add_argument("--pages", type=int, help="only this many pages, the same random pick every time")
    ap.add_argument("--out")
    a = ap.parse_args()
    folder = Path(a.folder)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True) if a.out else None
    out = Path(a.out or ROOT / "results" / f"{folder.name}.jsonl")
    done = {json.loads(l)["id"] for l in out.open()} if out.exists() else set()
    todo = [m for m in json.loads((folder / "labels.json").read_text())
            if m["split"] == a.split]
    if a.pages and a.pages < len(todo):
        todo = [todo[i] for i in sorted(random.Random(1).sample(range(len(todo)), a.pages))]
    todo = [m for m in todo if m["id"] not in done]
    if a.only:
        todo = [m for part in a.only.split(",") for m in todo if part in m["id"]]
    if a.reverse:
        todo.reverse()
    if not todo:
        return print("complete")
    start = time.time()
    from thumbproof.engine_mlx import PatramMLX
    reader, boxes = PatramMLX(max_crops=a.crops), Boxes()
    print(f"{len(done)} done, {len(todo)} to go, loaded in {time.time() - start:.0f}s", flush=True)
    longest = 0
    for m in todo:
        if time.time() - start + longest > a.budget or free_memory() < a.min_free:
            break
        t0 = time.time()
        im = Image.open(folder / m["image"]).convert("RGB")
        page = reader.read(im)
        names = [f["name"] for f in m["fields"]]
        plain = reader.ask_many(page, [PLAIN.format(name=n) for n in names])
        rows = [r.dict() for r in examine(reader, im, m["fields"], boxes(im), page)]
        for f, r, p in zip(m["fields"], rows, plain):
            r.update(truth=f["value"], plain=p.text, plain_prob=p.min_prob,
                     correct=same(r["answer"], f["value"], f["type"]) if f["value"] is not None else False)
        rec = {"id": m["id"], "kind": m.get("kind"), "condition": m.get("condition"), "split": m["split"],
               "attack": m.get("attack"), "read_s": round(page.seconds, 2), "seconds": round(time.time() - t0, 1),
               "model": reader.name, "crops": a.crops, "fields": rows}
        with out.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
        longest = max(longest, time.time() - t0)
        ok = sum(r["correct"] for r in rows)
        print(f"{m['id']}: {ok}/{sum(f['value'] is not None for f in m['fields'])} right, {rec['seconds']}s", flush=True)


if __name__ == "__main__":
    main()
