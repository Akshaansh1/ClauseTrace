import pytest

from app.services.extractor import FieldResult
from eval.cuad import Label
from eval.run_eval import summarize
from eval.scoring import is_correct, label_parties


@pytest.mark.parametrize(
    ("field", "value", "answer", "correct"),
    [
        ("agreement_date", "1998-09-21", "9/21/98", True),
        ("agreement_date", "1998-09-22", "9/21/98", False),
        ("agreement_date", None, "9/21/98", False),
        ("agreement_date", "2000-07-31", "07/31/2000; 07/[]/2000", True),
        ("agreement_date", None, "[]/[]/2020", True),  # blank in the contract
        ("agreement_date", "2020-01-01", "[]/[]/2020", False),
        ("governing_law", "State of New York", "New York", True),
        ("governing_law", "New Jersey", "New York", False),
        ("governing_law", "Ontario", "Ontario, Canada", True),
        ("governing_law", "England and Wales", "England; Wales", True),
        ("governing_law", "PRC", "People's Republic of China", True),
        ("governing_law", "Texas", "Texas; Singapore", False),  # incomplete
        ("governing_law", None, "", True),
        ("governing_law", "Texas", "", False),
        ("parties", ["ACME, Inc.", "Bolt LLC"], 'Acme Inc. ("Acme"); Bolt LLC ("Bolt")', True),
        ("parties", ["Acme Inc."], "Acme Inc.; Bolt LLC", False),
        ("parties", ["Acme Inc.", "Bolt LLC", "Zeta"], "Acme Inc.; Bolt LLC", False),
        ("parties", ["Acme Corporation"], "Acme Corp. d/b/a Zeta", True),
        ("parties", None, "Acme Inc.; Bolt LLC", False),
    ],
)
def test_values_are_compared_with_labels(field, value, answer, correct):
    result = FieldResult(field, "verified", value)
    assert is_correct(result, Label(["clause"], answer)) is correct


def test_liability_cap_is_compared_by_overlap():
    clause = "In no event shall the total liability of either party exceed the fees paid."
    label = Label([clause], "Yes")
    right = FieldResult("liability_cap", "verified", "total liability of either party exceed the")
    wrong = FieldResult("liability_cap", "verified", "The fees are due in either thirty days.")
    nothing = FieldResult("liability_cap", "not_found")
    assert is_correct(right, label)
    assert not is_correct(wrong, label)
    assert not is_correct(nothing, label)
    assert is_correct(nothing, Label([], "No"))
    assert not is_correct(right, Label([], "No"))


def test_a_failed_call_is_never_scored_as_a_correct_not_found():
    failed = FieldResult("governing_law", "needs_review", reason="llm_error")
    assert not is_correct(failed, Label([], ""))


def test_party_labels_are_cleaned():
    answer = '(Acme Inc. ("Acme"); Bolt LLC ("Bolt"; Acme and Bolt (individually a "Party")'
    assert label_parties(answer) == ["Acme Inc.", "Bolt LLC"]


def test_summary_counts():
    def row(status, correct, clauses):
        return {
            "field": "governing_law",
            "status": status,
            "correct": correct,
            "label_clauses": clauses,
        }

    rows = [
        row("verified", True, ["x"]),
        row("verified", False, ["x"]),
        row("needs_review", True, ["x"]),
        row("not_found", False, ["x"]),
        row("not_found", True, []),
    ]
    line = summarize(rows).splitlines()[-1]
    assert line == "| **all fields** | 3/5 (60%) | 1/2 (50%) | 1/5 (20%) | 1/4 (25%) |"
