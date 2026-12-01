"""Course analytics and Feishu configuration."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Integer
from sqlmodel import Field, SQLModel


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class LearningEvent(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint("event_type IN ('view', 'heartbeat', 'complete')"),
        CheckConstraint("duration_seconds BETWEEN 0 AND 300"),
        Index("ix_learningevent_course_date", "course_id", "created_at"),
    )

    id: int | None = Field(default=None, primary_key=True)
    org_id: int = Field(
        sa_column=Column(
            Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False
        )
    )
    course_id: int = Field(
        sa_column=Column(
            Integer, ForeignKey("course.id", ondelete="CASCADE"), nullable=False
        )
    )
    activity_id: int | None = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("activity.id", ondelete="CASCADE")),
    )
    user_id: int = Field(
        sa_column=Column(
            Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        )
    )
    event_type: str
    duration_seconds: int = 0
    created_at: str = Field(default_factory=utc_timestamp)


class FeishuSyncConfig(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    config_uuid: str = Field(default_factory=lambda: f"feishu_{uuid4()}", unique=True)
    org_id: int = Field(
        sa_column=Column(
            Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False
        )
    )
    course_id: int = Field(
        sa_column=Column(
            Integer,
            ForeignKey("course.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        )
    )
    webhook_url: str | None = None
    bitable_app_token: str | None = None
    bitable_table_id: str | None = None
    notify_new_submission: bool = True
    notify_unanswered_discussion: bool = True
    last_synced_at: str | None = None
    last_sync_status: str | None = None
    created_at: str = Field(default_factory=utc_timestamp)
    updated_at: str = Field(default_factory=utc_timestamp)
