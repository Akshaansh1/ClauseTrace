"""Turn a PDF into chunks of text that remember their page."""

from dataclasses import dataclass

import pymupdf

MAX_CHUNK_CHARS = 1200


class PdfError(Exception):
    """The file cannot be used. The message is shown to the user."""


@dataclass(frozen=True)
class TextChunk:
    page: int  # starts at 1, as in a PDF viewer
    position: int  # starts at 0, order within the document
    text: str


def parse_pdf(data: bytes) -> tuple[int, list[TextChunk]]:
    """Return the page count and the chunks. Chunks never overlap and never cross a page."""
    try:
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise PdfError("This PDF is password-protected.")
            pages = [_paragraphs(page) for page in pdf]
    except (pymupdf.FileDataError, pymupdf.EmptyFileError, RuntimeError, ValueError) as error:
        raise PdfError("This PDF is damaged and cannot be read.") from error

    chunks: list[TextChunk] = []
    for page_number, paragraphs in enumerate(pages, start=1):
        for text in _pack(paragraphs):
            chunks.append(TextChunk(page_number, len(chunks), text))
    if not chunks:
        raise PdfError("This PDF has no text. Scanned contracts are not supported.")
    return len(pages), chunks


def _paragraphs(page: pymupdf.Page) -> list[str]:
    # Leaving out TEXT_PRESERVE_LIGATURES turns the single character "ﬁ" into "fi".
    blocks = page.get_text("blocks", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)
    texts = (_clean(block[4]) for block in blocks if block[6] == 0)  # type 0 is text, 1 is image
    return [text for text in texts if text]


def _clean(text: str) -> str:
    """Drop characters PostgreSQL cannot store: NUL and broken surrogates."""
    return text.replace("\x00", "").encode("utf-8", "ignore").decode().strip()


def _pack(paragraphs: list[str]) -> list[str]:
    """Join paragraphs until a chunk is full. A paragraph that is too long is split by line."""
    pieces: list[str] = []
    for paragraph in paragraphs:
        pieces += [paragraph] if len(paragraph) <= MAX_CHUNK_CHARS else paragraph.splitlines()

    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + len(piece) + 1 > MAX_CHUNK_CHARS:
            chunks.append(current)
            current = piece
        else:
            current = f"{current}\n{piece}" if current else piece
    if current.strip():
        chunks.append(current)
    return chunks
