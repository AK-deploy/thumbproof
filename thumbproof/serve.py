"""python -m thumbproof serve: the same page as the demo, with Patram behind it, so you can add your own document.

Listens on this machine only. Pages you add are kept in memory and gone when it stops.
"""
import io
import json
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image, ImageOps

from .draw import WEB, label_line

LIMIT = 25_000_000
STATE = {"accept": "stamped", "review": "check", "abstain": "blank"}


def load(blob):
    if blob[:5] == b"%PDF-":
        import pypdfium2
        return pypdfium2.PdfDocument(blob)[0].render(scale=2.2).to_pil().convert("RGB")
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(blob))).convert("RGB")
    im.thumbnail((1800, 1800))
    return im


def as_page(name, im, rows, lines):
    return {"id": name, "image": f"own/{name}.jpg", "alt": "Your page", "condition": "yours", "w": im.width, "h": im.height,
            "fields": [{"name": r["name"], "answer": r["answer"], "covered": r["covered"], "thumb": r["thumb"],
                        "box": r["boxes"][0] if r["boxes"] else None, "at": None if r["boxes"] else label_line(r["name"], lines),
                        "state": STATE[r["status"]], "why": (r["why"] or [""])[0], "really": None} for r in rows]}


def handler(run):
    own = {}

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(WEB), **k)

        def log_message(self, *a):
            pass

        def reply(self, code, body, kind="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0].lstrip("/")
            if path == "live.json":
                return self.reply(200, b"true")
            if path in own:
                return self.reply(200, own[path], "image/jpeg")
            super().do_GET()

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            if self.path != "/check" or not 0 < size <= LIMIT:
                return self.reply(400, b'{"error": "Pages up to 25 MB"}')
            try:
                im = load(self.rfile.read(size))
            except Exception:
                return self.reply(400, b'{"error": "Not a picture or PDF"}')
            try:
                rows, lines = run(im)
            except Exception as e:
                print("Patram stopped:", e, flush=True)
                return self.reply(500, b'{"error": "Try again"}')
            name = f"own-{len(own) + 1}"
            jpg = io.BytesIO()
            im.save(jpg, "JPEG", quality=88)
            own[f"own/{name}.jpg"] = jpg.getvalue()
            self.reply(200, json.dumps(as_page(name, im, rows, lines), ensure_ascii=False).encode())
    return Handler


def patram():
    from .check import check
    from .engine_mlx import PatramMLX
    from .thumb import Boxes
    reader, boxes = PatramMLX(max_crops=8), Boxes()
    return lambda im: check(reader, boxes, im)


def serve(port=8765, start=patram):
    """`start` loads the reader and returns what checks a page. Both happen on one thread, because MLX
    only works on the thread that loaded the model; pages sent together wait for each other there."""
    worker = ThreadPoolExecutor(1)
    run = worker.submit(start).result()
    server = ThreadingHTTPServer(("127.0.0.1", port), handler(lambda im: worker.submit(run, im).result()))
    print(f"Thumbproof is at http://127.0.0.1:{server.server_port}", flush=True)
    return server


def main(port=8765):
    serve(port).serve_forever()
