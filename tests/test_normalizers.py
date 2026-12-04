from datetime import date

import pytest

from redstring.normalizers import normalize_date, normalize_money, normalize_title

REF = "2023-10-05T14:00:00+00:00"  # a Thursday


@pytest.mark.parametrize("text, expected", [
    ("2023-10-02", "2023-10-02"), ("2023-10-02T12:00:00+00:00", "2023-10-02"),
    ("October 2, 2023", "2023-10-02"), ("Oct. 2, 2023", "2023-10-02"), ("Sept 2 2023", "2023-09-02"),
    ("2 October 2023", "2023-10-02"), ("Monday, October 2nd, 2023", "2023-10-02"),
    ("October 2023", "2023-10"), ("2021", "2021"),
    ("today", "2023-10-05"), ("yesterday", "2023-10-04"), ("tomorrow", "2023-10-06"),
    ("Tuesday", "2023-10-03"), ("on Tuesday", "2023-10-03"), ("Thursday", "2023-10-05"),
    ("last Tuesday", "2023-10-03"), ("last Thursday", "2023-09-28"), ("next Thursday", "2023-10-12"),
    ("next Monday", "2023-10-09"), ("this Friday", "2023-10-06"),
    ("last month", "2023-09"), ("next year", "2024"), ("Oct. 28", "2023-10-28"),
])
def test_dates(text, expected):
    assert normalize_date(text, REF) == expected


def test_dates_need_reference_or_give_up():
    assert normalize_date("last Tuesday") is None
    assert normalize_date("December 30", date(2024, 1, 3)) == "2023-12-30"
    for vague in ["last week", "recently", "10/02/2023", "the 1950s"]:
        assert normalize_date(vague, REF) is None


@pytest.mark.parametrize("text, expected", [
    ("$26.3 billion", (26.3e9, "USD")), ("$1,000 Bonus Bet", (1000.0, "USD")), ("€5m", (5e6, "EUR")),
    ("£2.5 bn", (2.5e9, "GBP")), ("GBP 1,200", (1200.0, "GBP")), ("300 USD", (300.0, "USD")),
    ("500 crore rupees", (5e9, "INR")), ("US$3 trillion", (3e12, "USD")), ("12 million dollars", (12e6, "USD")),
    ("Rs 450", (450.0, "INR")),
])
def test_money(text, expected):
    assert normalize_money(text) == expected


def test_money_needs_a_currency():
    for text in ["94%", "8-4", "seven counts", "15 km", "in 5 years 500 people"]:
        assert normalize_money(text) is None


@pytest.mark.parametrize("text, expected", [
    ("chief executive", "CEO"), ("OpenAI chief executive officer", "CEO"), ("CEO", "CEO"),
    ("former co-founder", "founder"), ("interim CFO", "CFO"), ("executive chairman", "chair"),
    ("Senior Vice President of Sales", "vice president"), ("President", "president"),
    ("search head", None), ("reporter", None),
])
def test_titles(text, expected):
    assert normalize_title(text) == expected
