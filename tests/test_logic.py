from pathlib import Path

import pytest
from PIL import Image

from thumbproof import decide, stress
from thumbproof.match import date, is_absent, number, same
from thumbproof.thumb import Line, examine, locate, nearest, read_rows


def test_numbers_and_dates():
    assert number("Rs. 1,23,456.50") == 123456.5
    assert number("45.500") == 45500          # Indonesian receipts in CORD
    assert same("4,842.00", "4842", "money")
    assert date("15.7.2015") == date("15/07/2015") == "2015-07-15"
    assert not same("not found", "not found")


def test_absent_wording():
    for t in ["not found", "Not found.", "I don't know", "The mobile number is not provided", "", "N/A"]:
        assert is_absent(t), t
    for t in ["1345271587", "Mr. A. Kumar", "Nandan Nair", "0"]:
        assert not is_absent(t), t


def test_locate_inside_a_longer_line():
    b = locate("696", [Line("Units Consumed: 696", (0, 0, 190, 20)), Line("4272", (0, 40, 40, 60))], "number")
    assert len(b) == 1 and b[0][0] > 120


class A:
    def __init__(self, text): self.text, self.min_prob, self.seconds = text, .9, 0.


class Double:
    """Test double, not a model: reads '4842' only where it is not covered, unless it is stubborn."""
    def __init__(self, box, stubborn=False): self.box, self.stubborn = box, stubborn
    def read(self, im): return im
    def yes(self, im, qs): return [1.0] * len(qs)

    def ask_many(self, im, qs, max_tokens=40):
        if im.size != (400, 200):
            return [A("1 | 4842")]
        x0, y0, x1, y1 = self.box
        seen = im.getpixel(((x0 + x1) // 2, (y0 + y1) // 2)) == (255, 255, 255)
        return [A("4842" if seen or self.stubborn else "not found") for _ in qs]


def test_thumb_lifts_a_read_and_catches_a_guess():
    im, box = Image.new("RGB", (400, 200), "white"), (100, 50, 180, 80)
    f, ln = [{"name": "total", "type": "money"}], [Line("4842", box)]
    good = examine(Double(box), im, f, ln)[0]
    assert good.thumb == "lifted" and good.reread_same and good.label == 1.0
    assert examine(Double(box, stubborn=True), im, f, ln)[0].thumb == "stuck"


def test_threshold_refuses_when_evidence_is_thin():
    assert decide.threshold([.9] * 10, [True] * 10, .02) is None
    assert decide.threshold([.9] * 200, [True] * 200, .02) == .9
    assert abs(decide.upper(0, 100) - .0295) < .001


@pytest.mark.skipif(not Path(stress.F).exists(), reason="pages are drawn with macOS fonts")
def test_stress_pages_are_repeatable_and_boxed():
    a, m = stress.draw("electricity", 1, "skew")
    b, n = stress.draw("electricity", 1, "skew")
    assert m == n and a.tobytes() == b.tobytes()
    for f in m["fields"]:
        assert (f["value"] is None) == (f["box"] is None)
        if f["box"]:
            assert 0 <= f["box"][0] < f["box"][2] <= a.width and 0 <= f["box"][1] < f["box"][3] <= a.height


def test_a_misread_still_gets_a_place_to_check():
    ln = [Line("Consumer No.: 4208295557", (0, 0, 240, 20)), Line("Bill Date", (0, 30, 90, 50))]
    assert locate("4208720557", ln, "id") == [] and nearest("4208720557", ln) == [(0, 0, 240, 20)]
    assert nearest("Gurpreet", ln) == []


def test_rows_come_back_in_order():
    assert read_rows("1 | 4,842.00\n2 | not clear\n4: 12", 4) == ["4,842.00", "not clear", "", "12"]


def test_a_registration_number_in_brackets_is_not_a_different_company():
    from thumbproof.match import same
    assert same("Farmasi Maluri S/B(587628-V)", "FARMASI MALURI S/B") and not same("99 SPEED MART S/D (519537-X)", "99 SPEED MART S/B")
