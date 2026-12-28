"""Download the public 4-bit copy of Patram 1.5 (4.6 GB) at a pinned revision and check every file's SHA-256."""
import hashlib
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = json.loads((ROOT / "scripts" / "model.sha256.json").read_text())
out = ROOT / "models" / "patram-mlx-4bit"
out.mkdir(parents=True, exist_ok=True)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1 << 24):
            h.update(block)
    return h.hexdigest()


def get(name):
    path = out / name
    if not (path.exists() and digest(path) == spec["files"][name]):
        urllib.request.urlretrieve(f"https://huggingface.co/{spec['repo']}/resolve/{spec['revision']}/{name}", path)
    if digest(path) != spec["files"][name]:
        path.unlink()
        raise SystemExit(f"{name}: checksum does not match, removed")


with ThreadPoolExecutor(4) as pool:
    list(pool.map(get, spec["files"]))
print(len(spec["files"]), "files checked in", out)
