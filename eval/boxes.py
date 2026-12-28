"""Record what the box finder sees on every page, so that scoring needs no image and no model.

  python eval/boxes.py stress:calib cord:calib ...      -> results/lines/<set>.jsonl
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image

from thumbproof.thumb import Boxes


def main():
    find = Boxes()
    (ROOT / "results" / "lines").mkdir(parents=True, exist_ok=True)
    for job in sys.argv[1:]:
        name, split = job.split(":")
        out = ROOT / "results" / "lines" / f"{name}.jsonl"
        done = {json.loads(x)["id"] for x in out.open()} if out.exists() else set()
        with out.open("a") as fh:
            for m in json.loads((ROOT / "data" / name / "labels.json").read_text()):
                if m["split"] == split and m["id"] not in done:
                    lines = find(Image.open(ROOT / "data" / name / m["image"]).convert("RGB"))
                    fh.write(json.dumps({"id": m["id"], "lines": [[ln.text, ln.box, ln.tilt] for ln in lines]}) + "\n")
                    fh.flush()
        print("done", job, flush=True)


if __name__ == "__main__":
    main()
