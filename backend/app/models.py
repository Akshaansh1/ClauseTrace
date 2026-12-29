"""Database tables."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# A value is a list of names for the parties field and a string for every other field.
Value = str | list[str]


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class FieldStatus(StrEnum):
    VERIFIED = "verified"
    NEEDS_REVIEW = "needs_review"
    NOT_FOUND = "not_found"
    APPROVED = "approved"
    CORRECTED = "corrected"


REVIEWED = (FieldStatus.APPROVED, FieldStatus.CORRECTED)


class Base(DeclarativeBase):
    type_annotation_map = {
        str: Text,
        datetime: DateTime(timezone=True),
        Value: JSONB(none_as_null=True),
    }


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)  # always stored in lower case
    password_hash: Mapped[str]  # Argon2id, with its salt inside; never the password
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class UserSession(Base):
    """One signed-in browser."""

    __tablename__ = "user_sessions"

    token_hash: Mapped[str] = mapped_column(primary_key=True)  # never the token itself
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[datetime]


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Empty only for contracts uploaded before accounts existed. Nobody can open those.
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    original_name: Mapped[str]
    status: Mapped[str] = mapped_column(default=DocumentStatus.UPLOADED)
    page_count: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    chunks: Mapped[list[Chunk]] = relationship(order_by="Chunk.position")
    extractions: Mapped[list[Extraction]] = relationship()

    @property
    def needs_review_count(self) -> int:
        return sum(item.status == FieldStatus.NEEDS_REVIEW for item in self.extractions)

    @property
    def reviewed_count(self) -> int:
        return sum(item.status in REVIEWED for item in self.extractions)


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (UniqueConstraint("document_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"))
    page: Mapped[int]
    position: Mapped[int]  # order within the document; this is the chunk_id the LLM sees
    text: Mapped[str]


class Extraction(Base):
    """What the LLM returned for one field. `value` is never changed by a review."""

    __tablename__ = "extractions"
    __table_args__ = (UniqueConstraint("document_id", "field"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"))
    field: Mapped[str]
    value: Mapped[Value | None] = mapped_column(JSONB(none_as_null=True))
    quote: Mapped[str | None]
    page: Mapped[int | None]
    status: Mapped[str]
    reason: Mapped[str | None]
    model: Mapped[str]
    prompt_version: Mapped[str]

    reviews: Mapped[list[Review]] = relationship(order_by="Review.id")

    @property
    def corrected_value(self) -> Value | None:
        """The person's value.

        None if the AI value stands, or if the status is `corrected` and the person said that the
        contract has no such clause.
        """
        return self.reviews[-1].new_value if self.status == FieldStatus.CORRECTED else None


class Review(Base):
    """One human decision. Rows are only ever added, so they form a history."""

    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    extraction_id: Mapped[int] = mapped_column(ForeignKey("extractions.id"), index=True)
    action: Mapped[str]
    old_value: Mapped[Value | None] = mapped_column(JSONB(none_as_null=True))
    new_value: Mapped[Value | None] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
