"""Copy chosen pages, Patram's recorded answers and the frozen policy's verdicts into web/.

  python scripts/export_demo.py electricity-300-photocopy marksheet-202-skew ...
"""
import json
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
import report
from thumbproof import decide

ALT = {"electricity": "Electricity bill", "school_fee": "School fee receipt", "marksheet": "Mark sheet", "invoice": "Tax invoice",
       "ration": "Ration shop receipt", "receipt": "Shop receipt"}
policy = json.loads((ROOT / "eval" / "policy.json").read_text())
model, cut = report.Logistic(policy["weights"]), policy["cut"]["Thumbproof"]["0.01"]
rows = [r for split in ("calib", "test") for r in report.load(split, ["stress", "cord", "sroie"])]
out = []
for name in sys.argv[1:]:
    of = name.split("-")[0] if name.split("-")[0] in ("cord", "sroie") else "stress"
    m = next(m for m in json.loads((ROOT / "data" / of / "labels.json").read_text()) if m["id"] == name)
    im = ImageOps.exif_transpose(Image.open(ROOT / "data" / of / m["image"])).convert("RGB")
    im.thumbnail((1240, 1700))
    im.save(ROOT / "web" / "pages" / f"{name}.jpg", quality=86)
    w = Image.open(ROOT / "data" / of / m["image"]).width
    k, fields = im.width / w, []
    size = lambda b: [round(v * k) for v in b] if b else None
    for r, f in zip([r for r in rows if r["page"] == name], m["fields"]):
        st = decide.status(r, model([decide.signals(r)])[0], cut)
        fields.append({"name": r["name"], "answer": r["answer"], "covered": r["covered"], "thumb": r["thumb"], "box": size(r["boxes"][0]) if r["boxes"] else None,
                       "at": size(f.get("box")), "state": {"accept": "stamped", "review": "check", "abstain": "blank"}[st],
                       "why": decide.why(r)[0] if st == "review" else "", "really": None if r["ok"] or not r["said"] else r["truth"] or "not printed"})
    out.append({"id": name, "image": f"pages/{name}.jpg", "alt": ALT[m["kind"]], "condition": m["condition"], "w": im.width, "h": im.height, "fields": fields})
    print(name, [(f["name"], f["answer"], f["state"], f["why"], f["really"]) for f in fields if f["state"] != "stamped"])
(ROOT / "web" / "pages.json").write_text(json.dumps(out))
keep = {f"{n}.jpg" for n in sys.argv[1:]}
for f in (ROOT / "web" / "pages").glob("*.jpg"):
    if f.name not in keep:
        f.unlink()
