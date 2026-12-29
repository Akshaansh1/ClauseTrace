"""Run all five fields for one document and save the results."""

import logging
import uuid

from sqlalchemy import delete, select, update

from app.db import SessionLocal
from app.models import REVIEWED, Chunk, Document, DocumentStatus, Extraction, FieldStatus
from app.services.extractor import PROMPT_VERSION, FieldResult, extract_field
from app.services.fields import FIELDS, Field
from app.services.llm import LLM

logger = logging.getLogger(__name__)


def run_extraction(document_id: uuid.UUID, llm: LLM) -> None:
    """Extract every field a person has not reviewed yet. Reviewed fields are left alone.

    Each field is saved as soon as it is ready, so the reviewer sees results arrive one by one.
    """
    try:
        with SessionLocal.begin() as session:
            session.execute(
                delete(Extraction).where(
                    Extraction.document_id == document_id, Extraction.status.not_in(REVIEWED)
                )
            )
            reviewed = session.scalars(
                select(Extraction.field).where(Extraction.document_id == document_id)
            ).all()
            chunks = session.scalars(
                select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.position)
            ).all()

        for field in FIELDS:
            if field.name in reviewed:
                continue
            # No database connection is held while waiting for the LLM.
            result = _extract_safely(field, chunks, llm)
            with SessionLocal.begin() as session:
                session.add(
                    Extraction(
                        document_id=document_id,
                        field=result.field,
                        value=result.value,
                        quote=result.quote,
                        page=result.page,
                        status=result.status,
                        reason=result.reason,
                        model=llm.model,
                        prompt_version=PROMPT_VERSION,
                    )
                )

        with SessionLocal.begin() as session:
            _set_status(session, document_id, DocumentStatus.COMPLETED)
        logger.info("extraction completed", extra={"document_id": str(document_id)})
    except Exception:
        logger.exception("extraction failed", extra={"document_id": str(document_id)})
        with SessionLocal.begin() as session:
            _set_status(session, document_id, DocumentStatus.FAILED)


def fail_interrupted_documents() -> None:
    """Called at startup: work that was running when the API stopped will never finish."""
    with SessionLocal.begin() as session:
        session.execute(
            update(Document)
            .where(Document.status == DocumentStatus.PROCESSING)
            .values(status=DocumentStatus.FAILED)
        )


def _extract_safely(field: Field, chunks: list[Chunk], llm: LLM) -> FieldResult:
    """One broken field must not stop the other four."""
    try:
        return extract_field(field, chunks, llm)
    except Exception:
        logger.exception("field failed", extra={"field": field.name})
        return FieldResult(field.name, FieldStatus.NEEDS_REVIEW, reason="internal_error")


def _set_status(session, document_id: uuid.UUID, status: DocumentStatus) -> None:
    session.execute(update(Document).where(Document.id == document_id).values(status=status))
