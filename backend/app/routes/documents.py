import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.auth import CurrentUser
from app.config import settings
from app.db import SessionDep
from app.models import Chunk, Document, DocumentStatus, Extraction, User
from app.schemas import DocumentDetail, DocumentSummary
from app.services.fields import FIELDS
from app.services.llm import LLM, get_llm
from app.services.pdf_parser import PdfError, parse_pdf
from app.services.pipeline import run_extraction

router = APIRouter(prefix="/documents")

MAX_BYTES = 10 * 1024 * 1024
FIELD_ORDER = [field.name for field in FIELDS]


@router.post("", status_code=201)
def upload(file: UploadFile, session: SessionDep, user: CurrentUser) -> DocumentSummary:
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "The file is larger than 10 MB.")
    if b"%PDF-" not in data[:1024]:  # look at the content; a file name proves nothing
        raise HTTPException(415, "The file is not a PDF.")
    try:
        page_count, chunks = parse_pdf(data)
    except PdfError as error:
        raise HTTPException(422, str(error)) from error

    document = Document(
        id=uuid.uuid4(),
        owner_id=user.id,
        original_name=_display_name(file.filename),
        page_count=page_count,
        chunks=[Chunk(page=c.page, position=c.position, text=c.text) for c in chunks],
    )
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    path = settings.upload_dir / f"{document.id}.pdf"  # never the uploaded file name
    path.write_bytes(data)
    try:
        session.add(document)
        session.commit()
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return DocumentSummary.model_validate(document)


@router.get("")
def list_documents(session: SessionDep, user: CurrentUser) -> list[DocumentSummary]:
    documents = session.scalars(
        select(Document)
        .where(Document.owner_id == user.id)
        .order_by(Document.created_at.desc())
        .options(selectinload(Document.extractions))
    )
    return [DocumentSummary.model_validate(document) for document in documents]


@router.get("/{document_id}")
def get_document(document_id: uuid.UUID, session: SessionDep, user: CurrentUser) -> DocumentDetail:
    return _detail(session, document_id, user)


@router.post("/{document_id}/extract", status_code=202)
def extract(
    document_id: uuid.UUID,
    session: SessionDep,
    user: CurrentUser,
    background: BackgroundTasks,
    llm: Annotated[LLM | None, Depends(get_llm)],
) -> DocumentDetail:
    """Start extraction and return at once. Poll GET /documents/{id} until it has finished."""
    _detail(session, document_id, user)  # stops here if the contract is not theirs
    if llm is None:
        raise HTTPException(503, "No API key is set on the server for the chosen AI service.")
    # One UPDATE both checks and sets the status, so two requests cannot start the same work.
    started = session.scalar(
        update(Document)
        .where(Document.id == document_id, Document.status != DocumentStatus.PROCESSING)
        .values(status=DocumentStatus.PROCESSING)
        .returning(Document.id)
    )
    session.commit()
    if started is None:
        raise HTTPException(409, "Extraction is already running.")
    background.add_task(run_extraction, document_id, llm)
    return _detail(session, document_id, user)


def _detail(session: Session, document_id: uuid.UUID, user: User) -> DocumentDetail:
    """Other people's contracts look the same as contracts that do not exist."""
    document = session.scalar(
        select(Document)
        .where(Document.id == document_id, Document.owner_id == user.id)
        .options(selectinload(Document.extractions).selectinload(Extraction.reviews))
        .execution_options(populate_existing=True)
    )
    if document is None:
        raise HTTPException(404, "Document not found.")
    detail = DocumentDetail.model_validate(document)
    detail.extractions.sort(key=lambda extraction: FIELD_ORDER.index(extraction.field))
    return detail


def _display_name(name: str | None) -> str:
    """The uploaded name is only shown, never used as a path."""
    cleaned = "".join(character for character in name or "" if character.isprintable())
    return cleaned[:255] or "contract.pdf"
