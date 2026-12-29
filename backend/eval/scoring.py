"""Decide whether an extracted value agrees with the CUAD label.

The value is scored whatever its status is, so a right value that was sent to review still
counts as right. When the label has no usable value (no such clause, or a date left blank in the
contract), the right answer is no value.
"""

import re
from datetime import date
from difflib import SequenceMatcher

from app.models import Value
from app.services.extractor import FieldResult
from app.services.fields import DATE_FIELDS
from eval.cuad import Label

# The AI service gave no answer. That says nothing about accuracy, so the run is not valid.
OUTAGES = ("llm_error", "llm_account_error", "llm_daily_limit", "internal_error")
# With these, an empty value must not be scored as a correct "not found".
FAILURES = (*OUTAGES, "invalid_llm_response")

_COMPANY_WORDS = {
    "corporation": "corp",
    "incorporated": "inc",
    "limited": "ltd",
    "company": "co",
}
_LAW_FILLER = set(
    "the state commonwealth province republic federal people s of and law laws".split()
)
_LAW_ALIASES = {"prc": "china", "english": "england"}


def is_correct(result: FieldResult, label: Label) -> bool:
    if result.reason in FAILURES:
        return False
    if result.field == "liability_cap":
        return _cap_agrees(result.value, label)
    if result.field in DATE_FIELDS:
        dates = label_dates(label.answer)
        return result.value in dates if dates else result.value is None
    if result.field == "governing_law":
        laws = label_laws(label.answer)
        return _law_words(result.value or "") in laws if laws else result.value is None
    return _parties_agree(result.value or [], label_parties(label.answer))


def label_dates(answer: str) -> set[str]:
    """'07/31/2000; 07/[]/2000' becomes {'2000-07-31'}. CUAD writes the month first."""
    dates = set()
    for month, day, year in re.findall(r"\b(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})\b", answer):
        full_year = int(year) if len(year) == 4 else int(year) + (1900 if int(year) >= 69 else 2000)
        dates.add(date(full_year, int(month), int(day)).isoformat())
    return dates


def label_laws(answer: str) -> list[frozenset[str]]:
    """Return the accepted answers as sets of words: 'Ontario, Canada' also accepts 'Ontario'."""
    places = [place for place in answer.split(";") if re.search(r"[A-Za-z]", place)]
    if not places:
        return []
    return [
        _law_words(" ".join(places)),
        _law_words(" ".join(place.split(",")[0] for place in places)),
    ]


def label_parties(answer: str) -> list[str]:
    """'Acme Inc. ("Acme"); Bolt LLC' becomes ['Acme Inc.', 'Bolt LLC']."""
    names = []
    for part in answer.split(";"):
        if "individually" in part.lower():  # 'A and B (individually a "Party")' repeats the others
            continue
        name = part.strip().lstrip("(")
        name = re.sub(r"\([^()]*\)", "", name).split("(")[0].strip()
        if name:
            names.append(name)
    return names


def _law_words(text: str) -> frozenset[str]:
    words = re.findall(r"[a-z]+", text.lower())
    return frozenset(_LAW_ALIASES.get(word, word) for word in words if word not in _LAW_FILLER)


def _parties_agree(found: list[str], labelled: list[str]) -> bool:
    """Every labelled party was found, and nothing else."""
    return all(any(_same_party(a, b) for b in labelled) for a in found) and all(
        any(_same_party(a, b) for a in found) for b in labelled
    )


def _same_party(a: str, b: str) -> bool:
    """Same name, or one continues the other: 'Acme' and 'Acme Inc. d/b/a Zeta'."""
    first, second = _name_words(a), _name_words(b)
    shorter = min(len(first), len(second))
    return shorter > 0 and first[:shorter] == second[:shorter]


def _name_words(name: str) -> list[str]:
    words = re.findall(r"\w+", name.lower().replace(".", "").replace("'", ""))
    return [_COMPANY_WORDS.get(word, word) for word in words if word != "the"]


def _cap_agrees(value: Value | None, label: Label) -> bool:
    if label.answer.lower() != "yes":
        return value is None
    return value is not None and any(_overlaps(value, clause) for clause in label.clauses)


def _overlaps(first: str, second: str) -> bool:
    """Do the texts share an unbroken run of words at least half as long as the shorter one?"""
    a, b = (re.findall(r"\w+", text.lower()) for text in (first, second))
    if not a or not b:
        return False
    run = SequenceMatcher(None, a, b, autojunk=False).find_longest_match().size
    return run >= min(len(a), len(b)) / 2
