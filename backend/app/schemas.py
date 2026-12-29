"""What the API accepts and returns."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, SecretStr

from app.models import DocumentStatus, FieldStatus, Value


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Credentials(BaseModel):
    email: str
    password: SecretStr  # prints as '**********', so it cannot end up in a log


class NewAccount(Credentials):
    invite_code: SecretStr = SecretStr("")


class SignUpRules(BaseModel):
    invite_required: bool


class UserOut(ApiModel):
    id: int
    email: str


class DocumentSummary(ApiModel):
    id: uuid.UUID
    original_name: str
    status: DocumentStatus
    page_count: int
    created_at: datetime
    needs_review_count: int
    reviewed_count: int


class ExtractionOut(ApiModel):
    id: int
    field: str
    value: Value | None  # always the original AI value
    corrected_value: Value | None  # with status "corrected", null means "no such clause"
    quote: str | None
    page: int | None
    status: FieldStatus
    reason: str | None
    model: str
    prompt_version: str


class DocumentDetail(DocumentSummary):
    extractions: list[ExtractionOut]


class ReviewIn(BaseModel):
    action: Literal["approve", "correct", "not_in_contract"]
    value: Value | None = None  # required for "correct", ignored otherwise
