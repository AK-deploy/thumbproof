import io
import json
import threading
import urllib.error
import urllib.request

import pytest
from PIL import Image

from thumbproof.serve import serve
from thumbproof.thumb import Line


@pytest.fixture
def site():
    row = {"name": "Total", "answer": "50", "covered": "not found", "thumb": "lifted", "boxes": [(10, 10, 40, 20)], "status": "accept", "why": []}
    def start():
        home = threading.get_ident()

        def run(im):
            assert threading.get_ident() == home, "MLX works only on the thread that loaded the model"
            if im.width == 13:
                raise RuntimeError("reader broke")
            return [row, {**row, "name": "Tax", "boxes": [], "status": "review", "why": ["No such label"]}], [Line("Tax", (5, 30, 30, 40))]
        return run
    s = serve(0, start)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/"
    s.shutdown()


def test_a_page_goes_in_and_its_verdicts_come_back(site):
    b = io.BytesIO()
    Image.new("RGB", (200, 100), "white").save(b, "PNG")
    page = json.load(urllib.request.urlopen(urllib.request.Request(site + "check", b.getvalue())))
    assert [f["state"] for f in page["fields"]] == ["stamped", "check"] and page["fields"][1]["at"] == [5, 30, 30, 40]
    assert urllib.request.urlopen(site + page["image"]).headers["Content-Type"] == "image/jpeg"
    assert urllib.request.urlopen(site).status == 200


def test_something_that_is_not_a_page_is_refused(site):
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(urllib.request.Request(site + "check", b"hello"))
    assert e.value.code == 400


def test_a_reader_that_breaks_says_so(site):
    b = io.BytesIO()
    Image.new("RGB", (13, 13), "white").save(b, "PNG")
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(urllib.request.Request(site + "check", b.getvalue()))
    assert e.value.code == 500 and json.load(e.value)["error"]
