from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.auth import CurrentUser
from app.db import SessionDep
from app.models import Document, DocumentStatus, Extraction, FieldStatus, Review
from app.schemas import ExtractionOut, ReviewIn
from app.services.validators import clean_correction

router = APIRouter(prefix="/extractions")


@router.post("/{extraction_id}/review")
def review(
    extraction_id: int, body: ReviewIn, session: SessionDep, user: CurrentUser
) -> ExtractionOut:
    """Approve the AI value, store a correction beside it, or say there is no such clause."""
    # Lock the document so that a new extraction cannot start halfway through this review.
    document = session.scalar(
        select(Document)
        .join(Extraction)
        .where(Extraction.id == extraction_id, Document.owner_id == user.id)
        .with_for_update(of=Document)
    )
    extraction = session.get(Extraction, extraction_id) if document else None
    if document is None or extraction is None:
        raise HTTPException(404, "Extraction not found. It may have been replaced by a new run.")
    if document.status == DocumentStatus.PROCESSING:
        raise HTTPException(409, "Extraction is running. Try again when it has finished.")

    current = (
        extraction.corrected_value
        if extraction.status == FieldStatus.CORRECTED
        else extraction.value
    )
    if body.action == "approve":
        # A missing clause can be approved: the person agrees it is not there. A failed check that
        # produced no value has nothing to approve.
        if extraction.value is None and extraction.reason is not None:
            raise HTTPException(422, "There is no value to approve. Enter a correction instead.")
        if extraction.reason == "invalid_date":
            raise HTTPException(422, "This is not a real date. Enter a correction instead.")
        new_value, extraction.status = extraction.value, FieldStatus.APPROVED
    elif body.action == "not_in_contract":
        new_value, extraction.status = None, FieldStatus.CORRECTED
    else:
        try:
            new_value = clean_correction(extraction.field, body.value)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        extraction.status = FieldStatus.CORRECTED

    extraction.reviews.append(Review(action=body.action, old_value=current, new_value=new_value))
    session.commit()
    return ExtractionOut.model_validate(extraction)
