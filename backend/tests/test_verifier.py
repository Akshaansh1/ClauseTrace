from dataclasses import dataclass

import pytest

from app.services.verifier import contains, find_quote


@dataclass
class FakeChunk:
    page: int
    position: int
    text: str


CHUNKS = [
    FakeChunk(1, 0, "This license is non-exclusive. The Supplier is unable to assign it."),
    FakeChunk(2, 1, "The Buyer shall not be liable for “indirect”\n  damages — of any kind."),
    FakeChunk(3, 2, "Total liability shall not exceed $1,000,000. This Agreement is governed by"),
    FakeChunk(4, 3, "the laws of the State of New York\u037e no other law applies."),
]


def test_exact_quote_is_found_with_its_page():
    assert find_quote("The Buyer shall not be liable", CHUNKS, 1) == 2


@pytest.mark.parametrize(
    "quote",
    [
        "liable for “indirect” damages",  # line break and double space in the contract
        'liable for "indirect" damages - of any kind.',  # straight quotes, plain dash
        "  liable\nfor “indirect”\u00a0damages ",
    ],
)
def test_spacing_quotes_and_dashes_do_not_matter(quote):
    assert find_quote(quote, CHUNKS, 1) == 2


def test_greek_question_mark_matches_a_semicolon():
    assert find_quote("State of New York; no other law applies", CHUNKS, 3) == 4


@pytest.mark.parametrize(
    "quote",
    [
        "This Agreement is governed by the laws of Mars",  # invented
        "The Buyer shall be liable",  # "not" was dropped
        "The Buyer shall now be liable",  # one word changed
        "able to assign it",  # cut out of "unable"
        "exclusive.",  # cut out of "non-exclusive"
        "Total liability shall not exceed $1,000",  # cut out of $1,000,000
        "Total liability shall not exceed $1,",
        "000,000. This Agreement",
        "",
        " \n\u200b",
    ],
)
def test_changed_or_invented_quote_is_not_found(quote):
    assert find_quote(quote, CHUNKS, 1) is None


@pytest.mark.parametrize("chunk_id", [0, 99, -1, None])
def test_wrong_chunk_id_falls_back_to_the_whole_contract(chunk_id):
    assert find_quote("The Buyer shall not be liable", CHUNKS, chunk_id) == 2


def test_quote_across_two_chunks_gets_the_page_it_starts_on():
    assert find_quote("governed by the laws of the State of New York", CHUNKS, 3) == 3


def test_named_chunk_wins_when_a_quote_appears_twice():
    chunks = [FakeChunk(1, 0, "New York"), FakeChunk(9, 1, "New York")]
    assert find_quote("New York", chunks, 1) == 9
    assert find_quote("New York", chunks, None) == 1


def test_contains_ignores_case_but_not_word_boundaries():
    assert contains("between ACME CORP. and Bolt", "Acme Corp.")
    assert not contains("between Acmeville and Bolt", "Acme")
