from datetime import date

import pytest

from app.services.validators import check_value, clean_correction, dates_in


@pytest.mark.parametrize(
    "text",
    [
        "March 5, 2020",
        "MARCH 5th, 2020",
        "Mar. 5 , 2020",
        "March 5,2020",
        "the 5th day of March, 2020",
        "5 st day of March 2020",
        "5 March 2020",
        "2020-03-05",
    ],
)
def test_written_dates_are_read(text):
    assert dates_in(f"made as of {text} (the Date)") == ({date(2020, 3, 5)}, set())


def test_numeric_dates():
    assert dates_in("3/25/2020") == ({date(2020, 3, 25)}, set())
    assert dates_in("25/3/20") == ({date(2020, 3, 25)}, set())
    assert dates_in("12/31/99") == ({date(1999, 12, 31)}, set())
    assert dates_in("4/4/2020") == ({date(2020, 4, 4)}, set())
    assert dates_in("3/4/2020") == (set(), {date(2020, 3, 4), date(2020, 4, 3)})


@pytest.mark.parametrize(
    "text", ["", "February 30, 2020", "May 2020", "13/13/2020", "March __, 2020"]
)
def test_text_without_a_real_date(text):
    assert dates_in(text) == (set(), set())


@pytest.mark.parametrize(
    ("value", "quote", "reason"),
    [
        ("2020-03-05", "made on March 5, 2020", None),
        ("2020-03-05", "made on March 5, 2020, effective April 1, 2020", None),
        ("2025-02-30", "made on February 30, 2025", "invalid_date"),
        ("March 5, 2020", "made on March 5, 2020", "invalid_date"),
        ("20200305", "made on March 5, 2020", "invalid_date"),
        ("2020-05-03", "made on March 5, 2020", "date_not_in_quote"),
        ("2020-03-01", "made in March 2020", "date_not_in_quote"),
        ("2020-03-04", "made on 3/4/2020", "ambiguous_date"),
        (None, "made on the Closing Date", "empty_value"),
    ],
)
def test_date_values(value, quote, reason):
    assert check_value("agreement_date", value, quote) == reason


@pytest.mark.parametrize(
    ("value", "quote", "reason"),
    [
        ("New York", "the laws of the State of New York", None),
        ("New York", "the laws of the STATE OF NEW YORK", None),
        ("Delaware", "the laws of the State of New York", "law_not_in_quote"),
        ("Virginia", "the laws of West Virginia", "law_not_in_quote"),
        ("West Virginia", "the laws of West Virginia", None),
        ("Virginia", "the laws of Virginia, not West Virginia", None),
        ("Mexico", "the laws of New  Mexico", "law_not_in_quote"),
        ("England", "This Agreement is governed by English law", None),
        ("England", "written in the English language", "law_not_in_quote"),
    ],
)
def test_governing_law_values(value, quote, reason):
    assert check_value("governing_law", value, quote) == reason


def test_every_party_must_be_in_the_quote():
    quote = "between ACME WIDGETS, INC. and Bolt Supply LLC"
    assert check_value("parties", ["Acme Widgets, Inc.", "Bolt Supply LLC"], quote) is None
    assert check_value("parties", ["Acme Widgets, Inc.", "Zeta"], quote) == "party_not_in_quote"
    assert check_value("parties", [], quote) == "empty_value"


def test_liability_cap_must_be_in_the_quote():
    assert check_value("liability_cap", "not exceed $5", "shall not exceed $5.") is None
    assert check_value("liability_cap", "not exceed $9", "shall not exceed $5.") is not None


def test_corrections_are_cleaned():
    assert clean_correction("parties", [" Acme ", "Bolt"]) == ["Acme", "Bolt"]
    assert clean_correction("effective_date", " 2020-02-29 ") == "2020-02-29"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("effective_date", "2025-02-30"),
        ("effective_date", ["2025-02-03"]),
        ("parties", "Acme"),
        ("parties", []),
        ("parties", ["Acme", " "]),
        ("governing_law", "  "),
        ("governing_law", None),
    ],
)
def test_bad_corrections_are_refused(field, value):
    with pytest.raises(ValueError):
        clean_correction(field, value)
