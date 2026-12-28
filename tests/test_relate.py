from thumbproof.relate import relate


def f(answer, kind="money", boxes=1, plain=None):
    return {"answer": answer, "kind": kind, "boxes": [0] * boxes, "plain": plain or answer}


def test_a_bill_that_adds_up_marks_every_part_and_the_total():
    r = relate([f("1,493.30"), f("150.00"), f("21.80"), f("1,665.10"), f("99")])
    assert [x["adds"] for x in r] == [True, True, True, True, False]


def test_one_misread_digit_breaks_the_sum():
    assert not any(x["adds"] for x in relate([f("1,493.30"), f("150.00"), f("21.80"), f("3,665.18")]))


def test_one_printed_number_cannot_answer_two_questions():
    assert [x["shared"] for x in relate([f("23.000"), f("23.000"), f("5")])] == [True, True, False]
    assert not any(x["shared"] for x in relate([f("23.000", boxes=2), f("23.000", boxes=2)]))
    assert not any(x["shared"] for x in relate([f("not found"), f("not found")]))
