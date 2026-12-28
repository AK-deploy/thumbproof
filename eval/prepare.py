"""Turn the public receipt benchmarks into the same labelled format as the stress set.

CORD v2 (CC BY 4.0, naver-clova-ix/cord-v2): validation -> calibration, test -> test.
SROIE 2019 (CC BY 4.0 copy, jsdnrs/ICDAR2019-SROIE): 60 train pages -> calibration, 120 test pages -> test.
Pages are sampled with a fixed seed. A CORD field its annotators did not mark counts as "not on the page".
"""
import io
import json
import random
import urllib.request
from pathlib import Path

import pyarrow.parquet as pq
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
CORD = [("total", "total_price", "total price"), ("sub_total", "subtotal_price", "subtotal price"),
        ("sub_total", "tax_price", "tax amount"), ("total", "cashprice", "cash paid"), ("total", "changeprice", "change given")]
SROIE = [("company", "company name", "text"), ("date", "date", "date"), ("total", "total amount", "money")]


SOURCES = {
    "cord_val": "naver-clova-ix/cord-v2/resolve/main/data/validation-00000-of-00001-cc3c5779fe22e8ca.parquet",
    "cord_test": "naver-clova-ix/cord-v2/resolve/main/data/test-00000-of-00001-9c204eb3f4e11791.parquet",
    "sroie_train": "jsdnrs/ICDAR2019-SROIE/resolve/main/data/train-00000-of-00001.parquet",
    "sroie_test": "jsdnrs/ICDAR2019-SROIE/resolve/main/data/test-00000-of-00001.parquet"}


def fetch():
    RAW.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        if not (RAW / f"{name}.parquet").exists():
            tmp = RAW / f"{name}.part"
            urllib.request.urlretrieve("https://huggingface.co/datasets/" + url, tmp)
            tmp.rename(RAW / f"{name}.parquet")


def save(blob, path):
    im = Image.open(io.BytesIO(blob)).convert("RGB")
    im.thumbnail((1600, 1600))
    im.save(path, quality=92)


def cord():
    out = ROOT / "data" / "cord"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for file, split in (("cord_val", "calib"), ("cord_test", "test")):
        for i, r in enumerate(pq.read_table(RAW / f"{file}.parquet").to_pylist()):
            gt = json.loads(r["ground_truth"])["gt_parse"]
            fields = []
            for group, key, name in CORD:
                g = gt.get(group) or {}
                v = g.get(key) if isinstance(g, dict) else None
                if isinstance(v, list):
                    continue                      # two printed values under one label: no single right answer
                fields.append({"name": name, "type": "money", "value": v})
            pid = f"cord-{split}-{i:03d}"
            save(r["image"]["bytes"], out / f"{pid}.jpg")
            rows.append({"id": pid, "kind": "receipt", "condition": "photo", "split": split, "image": f"{pid}.jpg", "fields": fields})
    (out / "labels.json").write_text(json.dumps(rows))
    return rows


def sroie():
    out = ROOT / "data" / "sroie"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for file, split, n in (("sroie_train", "calib", 60), ("sroie_test", "test", 120)):
        t = pq.read_table(RAW / f"{file}.parquet")
        for i in sorted(random.Random(28).sample(range(t.num_rows), n)):
            r = t.slice(i, 1).to_pylist()[0]
            e = r["entities"]
            fields = [{"name": name, "type": typ, "value": e.get(k) or None} for k, name, typ in SROIE if e.get(k)]
            pid = f"sroie-{split}-{i:03d}"
            save(r["image"]["bytes"], out / f"{pid}.jpg")
            rows.append({"id": pid, "kind": "receipt", "condition": "scan", "split": split, "image": f"{pid}.jpg", "fields": fields})
    (out / "labels.json").write_text(json.dumps(rows))
    return rows


if __name__ == "__main__":
    fetch()
    for f in (cord, sroie):
        rows = f()
        q = [x for m in rows for x in m["fields"]]
        print(f.__name__, len(rows), "pages", len(q), "questions", sum(x["value"] is None for x in q), "not on the page")
