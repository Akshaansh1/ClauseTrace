"""Check that a value makes sense and is supported by its quote.

Each check returns None when the value is fine, or a short reason code when it is not.
"""

import re
from datetime import date

from app.models import Value
from app.services.fields import DATE_FIELDS, GOVERNING_LAW, LIABILITY_CAP, PARTIES
from app.services.verifier import contains, normalize

# "Virginia" must not be supported by a quote that says "West Virginia".
_LONGER_PLACE_NAMES = {
    "virginia": "west virginia",
    "mexico": "new mexico",
    "jersey": "new jersey",
    "ireland": "northern ireland",
}

# "governed by English law" supports the value "England".
_PLACE_ADJECTIVES = {"england": "english law"}

_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH = (
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
_DAY = r"(?<![0-9])([0-9]{1,2}) ?(?:st|nd|rd|th)?"
_YEAR = r"([0-9]{4})(?![0-9])"

_MONTH_FIRST = re.compile(rf"\b{_MONTH} ?{_DAY}[ ,]+{_YEAR}", re.IGNORECASE)  # March 5, 2020
_DAY_FIRST = re.compile(  # 5 March 2020, 5th day of March, 2020
    rf"{_DAY} ?(?:day )?(?:of )?{_MONTH}[ ,]+{_YEAR}", re.IGNORECASE
)
_ISO = re.compile(r"(?<![0-9])([0-9]{4})-([0-9]{2})-([0-9]{2})(?![0-9])")
_NUMERIC = re.compile(  # 3/5/2020 or 3/5/20
    r"(?<![0-9/-])([0-9]{1,2})[/-]([0-9]{1,2})[/-]([0-9]{4}|[0-9]{2})(?![0-9/-])"
)


def check_value(field: str, value: Value | None, quote: str) -> str | None:
    """Check an LLM value against its quote."""
    if not value:
        return "empty_value"
    if field == PARTIES.name:
        return None if all(contains(quote, name) for name in value) else "party_not_in_quote"
    if field in DATE_FIELDS:
        return _check_date(value, quote)
    if field == GOVERNING_LAW.name:
        return None if _names_place(quote, value) else "law_not_in_quote"
    if field == LIABILITY_CAP.name:
        return None if contains(quote, value) else "clause_not_in_quote"
    raise ValueError(f"unknown field: {field}")


def clean_correction(field: str, value: Value | None) -> Value:
    """Check a value typed by a person. It needs the right form, but no quote."""
    if not all(
        character.isprintable() or character.isspace() for character in "".join(value or "")
    ):
        raise ValueError("The value contains characters that cannot be saved.")  # such as NUL
    if field == PARTIES.name:
        names = [name.strip() for name in value] if isinstance(value, list) else []
        if not names or not all(names):
            raise ValueError("Enter at least one party name, and leave no name empty.")
        return names
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Enter a value.")
    if field in DATE_FIELDS and parse_iso_date(value.strip()) is None:
        raise ValueError("Enter a real date in the form YYYY-MM-DD.")
    return value.strip()


def parse_iso_date(text: str) -> date | None:
    # date.fromisoformat also accepts forms such as 20250105, so check the shape first.
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:  # the right shape, but no such day, for example 2025-02-30
        return None


def dates_in(text: str) -> tuple[set[date], set[date]]:
    """Return (certain, ambiguous) dates. 03/04/2020 is ambiguous: March 4 or 3 April."""
    text = normalize(text)
    certain: set[date | None] = set()
    ambiguous: set[date | None] = set()
    for month, day, year in _MONTH_FIRST.findall(text):
        certain.add(_make_date(year, _month_number(month), day))
    for day, month, year in _DAY_FIRST.findall(text):
        certain.add(_make_date(year, _month_number(month), day))
    for year, month, day in _ISO.findall(text):
        certain.add(_make_date(year, month, day))
    for first, second, year in _NUMERIC.findall(text):
        if len(year) == 2:
            year = ("19" if int(year) >= 69 else "20") + year
        readings = {_make_date(year, first, second), _make_date(year, second, first)} - {None}
        (certain if len(readings) == 1 else ambiguous).update(readings)
    return certain - {None}, ambiguous - {None}


def _check_date(value: str, quote: str) -> str | None:
    parsed = parse_iso_date(value)
    if parsed is None:
        return "invalid_date"
    certain, ambiguous = dates_in(quote)
    if parsed in certain:
        return None
    return "ambiguous_date" if parsed in ambiguous else "date_not_in_quote"


def _month_number(name: str) -> int:
    return _MONTHS.index(name[:3].lower()) + 1


def _make_date(year: str, month: str | int, day: str) -> date | None:
    try:
        return date(int(year), int(month), int(day))
    except ValueError:
        return None


def _names_place(quote: str, place: str) -> bool:
    name = normalize(place).casefold()
    if name in _PLACE_ADJECTIVES and contains(quote, _PLACE_ADJECTIVES[name]):
        return True
    longer = _LONGER_PLACE_NAMES.get(name)
    if longer:
        quote = normalize(quote).casefold().replace(longer, "")
    return contains(quote, place)
