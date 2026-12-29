"""Check in code, without the LLM, that a quote really is in the contract.

Matching is exact after normalization. Fuzzy matching is avoided on purpose: it could accept
a quote in which "not" was dropped, which reverses the meaning of a clause.
"""

import re
from collections.abc import Iterator, Sequence
from typing import Protocol


class ChunkLike(Protocol):
    page: int
    position: int
    text: str


# Characters that look the same on paper but have different codes.
_SAME_CHARACTER = str.maketrans(
    {
        **dict.fromkeys("“”„‟″", '"'),
        **dict.fromkeys("‘’‚‛′", "'"),
        **dict.fromkeys("‐‑‒–—―−", "-"),
        "\u037e": ";",  # Greek question mark, common in SEC filings where a semicolon belongs
        **dict.fromkeys("\u00ad\u200b\u200c\u200d\u2060\ufeff", None),  # invisible characters
    }
)


def normalize(text: str) -> str:
    """Standardize quotation marks and dashes, and collapse spaces and line breaks."""
    return " ".join(text.translate(_SAME_CHARACTER).split())


def find_quote(quote: str, chunks: Sequence[ChunkLike], chunk_id: int | None) -> int | None:
    """Return the page the quote is on, or None if it is not in the contract.

    A match in the chunk the LLM named wins. Otherwise the first match anywhere counts,
    including one that runs from one chunk into the next.
    """
    texts = [normalize(chunk.text) for chunk in chunks]
    contract = " ".join(texts)
    first_page = None
    for start in _matches(contract, normalize(quote)):
        chunk = chunks[_chunk_index(texts, start)]
        if chunk.position == chunk_id:
            return chunk.page
        if first_page is None:
            first_page = chunk.page
    return first_page


def contains(text: str, phrase: str) -> bool:
    """Is the phrase in the text, ignoring upper and lower case?"""
    matches = _matches(normalize(text).casefold(), normalize(phrase).casefold())
    return next(matches, None) is not None


def _chunk_index(texts: list[str], start: int) -> int:
    end = 0
    for index, text in enumerate(texts):
        end += len(text) + 1  # +1 for the space that joins the chunks
        if start < end:
            return index
    raise ValueError("start is outside the contract")


def _matches(text: str, phrase: str) -> Iterator[int]:
    """Yield every position where the phrase appears as whole words."""
    if not phrase:  # "" is inside every string, so it must never count as a match
        return
    start = text.find(phrase)
    while start != -1:
        end = start + len(phrase)
        if not (_is_cut(text, start) or _is_cut(text, end) or _after_non(text, start)):
            yield start
        start = text.find(phrase, start + 1)


def _is_cut(text: str, position: int) -> bool:
    """Would cutting the text here split a word or a number?

    Without this, "able to assign" is found in "unable to assign", and "$1,000" in "$1,000,000".
    """
    before, after = text[max(0, position - 2) : position], text[position : position + 2]
    return bool(
        (re.search(r"[^\W_]$", before) and re.match(r"[^\W_]", after))
        or (re.search(r"\d$", before) and re.match(r"[.,]\d", after))
        or (re.search(r"\d[.,]$", before) and re.match(r"\d", after))
    )


def _after_non(text: str, start: int) -> bool:
    """Does "non-" stand just before the match, as in "non-exclusive"?"""
    return bool(re.search(r"\bnon[- ]{1,2}$", text[max(0, start - 6) : start], re.IGNORECASE))
