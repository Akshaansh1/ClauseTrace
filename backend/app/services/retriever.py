"""BM25 keyword search: find the chunks most likely to answer a question.

A chunk scores higher when it contains more of the keywords, when those keywords are rare in
this contract, and when the chunk is short.
"""

import math
import re
from collections import Counter
from collections.abc import Sequence

from app.services.verifier import ChunkLike

TOP_K = 8
K1 = 1.5  # how quickly repeating the same word stops adding to the score
B = 0.75  # how strongly long chunks are marked down


def find_chunks[C: ChunkLike](chunks: Sequence[C], keywords: str, top_k: int = TOP_K) -> list[C]:
    """Return the best chunks, in the order they appear in the contract.

    The first chunk is always added: contracts open with their parties and dates.
    """
    counts = [Counter(_words(chunk.text)) for chunk in chunks]
    lengths = [count.total() for count in counts]
    average_length = sum(lengths) / len(lengths) if any(lengths) else 1.0

    scores = [0.0] * len(chunks)
    for word in set(_words(keywords)):
        containing = sum(word in count for count in counts)
        rarity = math.log(1 + (len(chunks) - containing + 0.5) / (containing + 0.5))
        for index, count in enumerate(counts):
            length_penalty = K1 * (1 - B + B * lengths[index] / average_length)
            scores[index] += rarity * count[word] * (K1 + 1) / (count[word] + length_penalty)

    best = sorted(range(len(chunks)), key=lambda index: scores[index], reverse=True)[:top_k]
    return [chunks[index] for index in sorted({*best, *range(len(chunks[:1]))})]


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())
