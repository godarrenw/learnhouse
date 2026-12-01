"""Course knowledge index and private learner interaction history."""

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from sqlalchemy import JSON, Column, Index, Text
from sqlmodel import Field, SQLModel

TutorMode = Literal["qa", "concept", "formula", "hint"]


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


class TutorChunk(SQLModel, table=True):
    __tablename__ = "tutor_chunk"
    __table_args__ = (
        Index("ix_tutor_chunk_course_activity", "course_id", "activity_id"),
    )

    id: int | None = Field(default=None, primary_key=True)
    chunk_uuid: str = Field(
        default_factory=lambda: f"tutor_chunk_{uuid4()}", unique=True
    )
    org_id: int = Field(foreign_key="organization.id", ondelete="CASCADE", index=True)
    course_id: int = Field(foreign_key="course.id", ondelete="CASCADE")
    activity_id: int = Field(foreign_key="activity.id", ondelete="CASCADE")
    chapter_name: str
    activity_name: str
    content_text: str = Field(sa_column=Column(Text, nullable=False))
    keywords_json: dict[str, int] = Field(sa_column=Column(JSON, nullable=False))
    created_at: str = Field(default_factory=utc_timestamp)
    updated_at: str = Field(default_factory=utc_timestamp)


class TutorInteraction(SQLModel, table=True):
    __tablename__ = "tutor_interaction"
    __table_args__ = (
        Index("ix_tutor_interaction_course_user", "course_id", "user_id", "id"),
    )

    id: int | None = Field(default=None, primary_key=True)
    interaction_uuid: str = Field(
        default_factory=lambda: f"tutor_interaction_{uuid4()}", unique=True
    )
    org_id: int = Field(foreign_key="organization.id", ondelete="CASCADE", index=True)
    course_id: int = Field(foreign_key="course.id", ondelete="CASCADE")
    activity_id: int | None = Field(
        default=None, foreign_key="activity.id", ondelete="SET NULL"
    )
    user_id: int = Field(foreign_key="user.id", ondelete="CASCADE")
    mode: str
    question: str = Field(sa_column=Column(Text, nullable=False))
    answer: str = Field(sa_column=Column(Text, nullable=False))
    citations_json: list[dict] = Field(sa_column=Column(JSON, nullable=False))
    helpful: bool | None = None
    created_at: str = Field(default_factory=utc_timestamp)
