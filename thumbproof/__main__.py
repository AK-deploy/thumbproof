"""python -m thumbproof serve
python -m thumbproof page.jpg [--fields "Consumer No., Amount payable"] [--target 0.02] [--out folder] [--json]"""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageOps


def pages(path):
    if path.lower().endswith(".pdf"):
        import pypdfium2
        return [p.render(scale=2.2).to_pil().convert("RGB") for p in pypdfium2.PdfDocument(path)]
    return [ImageOps.exif_transpose(Image.open(path)).convert("RGB")]


def main():
    ap = argparse.ArgumentParser(prog="thumbproof", description="Read a document with Patram 1.5 and say which values to trust.")
    ap.add_argument("files", nargs="+", help="pages, or the word serve for the web page")
    ap.add_argument("--fields", help="comma-separated; left out, Patram lists the fields itself")
    ap.add_argument("--target", type=float, default=.01, choices=[.01, .02, .05], help="error rate allowed among accepted values")
    ap.add_argument("--out", help="folder for copies of the pages with the result stamped on")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.files == ["serve"]:
        from .serve import main as web
        return web()
    from .check import check
    from .draw import stamp
    from .engine_mlx import PatramMLX
    from .thumb import Boxes
    reader, boxes = PatramMLX(max_crops=8), Boxes()
    names = [n.strip() for n in a.fields.split(",") if n.strip()] if a.fields else None
    everything = []
    for f in a.files:
        for i, im in enumerate(pages(f)):
            rows, lines = check(reader, boxes, im, names, a.target)
            if a.out:
                Path(a.out).mkdir(parents=True, exist_ok=True)
                stamp(im, rows, lines).save(Path(a.out) / f"{Path(f).stem}-{i + 1}.jpg", quality=92)
            everything.append({"file": f, "page": i + 1, "fields": rows})
            if not a.json:
                print(f"\n{f} page {i + 1}")
                for r in rows:
                    print(f"  {r['status']:8} {r['name'][:34]:34} {r['answer'][:44]:44} {', '.join(r['why']).lower()}".rstrip())
    if a.json:
        json.dump(everything, sys.stdout, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
