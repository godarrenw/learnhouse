"""Course-scoped Feishu settings, submission export and webhook delivery."""

import csv
import io
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field, field_validator
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.discussions import Discussion
from src.db.courses.courses import Course
from src.db.ext.analytics import FeishuSyncConfig, utc_timestamp
from src.services.ext.analytics.assignments import assignment_cell, assignment_data
from src.services.ext.analytics.dashboard import (
    build_dashboard,
    unanswered_discussions,
)
from src.services.ext.learning.common import display_name


def validate_webhook_url(value: str) -> str:
    if any(char.isspace() or ord(char) < 32 or char == "\\" for char in value):
        raise ValueError("Invalid Feishu webhook URL")
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or parsed.netloc not in {"open.feishu.cn", "open.larksuite.com"}
        or not parsed.path.startswith("/")
        or parsed.fragment
    ):
        raise ValueError("Use an HTTPS webhook on open.feishu.cn or open.larksuite.com")
    return value


class FeishuSettings(BaseModel):
    webhook_url: str | None = Field(default=None, max_length=2048)
    bitable_app_token: str | None = Field(default=None, max_length=256)
    bitable_table_id: str | None = Field(default=None, max_length=256)
    notify_new_submission: bool = True
    notify_unanswered_discussion: bool = True

    @field_validator("webhook_url")
    @classmethod
    def webhook_domain(cls, value: str | None) -> str | None:
        return validate_webhook_url(value) if value else None

    @field_validator("bitable_app_token", "bitable_table_id")
    @classmethod
    def clean_bitable_target(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


class FeishuConfigRead(FeishuSettings):
    config_uuid: str | None = None
    last_synced_at: str | None = None
    last_sync_status: str | None = None


async def load_config(db: AsyncSession, course: Course, *, lock: bool = False):
    query = select(FeishuSyncConfig).where(
        FeishuSyncConfig.course_id == course.id,
        FeishuSyncConfig.org_id == course.org_id,
    )
    if lock:
        query = query.with_for_update()
    return (await db.exec(query)).first()


async def save_config(db: AsyncSession, course: Course, settings: FeishuSettings):
    # Serialize first-time inserts as well as updates on PostgreSQL.
    await db.exec(select(Course.id).where(Course.id == course.id).with_for_update())
    config = await load_config(db, course, lock=True)
    if config is None:
        config = FeishuSyncConfig(org_id=course.org_id, course_id=course.id)
    elif config.webhook_url != settings.webhook_url:
        config.last_synced_at = None
        config.last_sync_status = None
    config.sqlmodel_update(settings.model_dump())
    config.updated_at = utc_timestamp()
    db.add(config)
    await db.commit()
    await db.refresh(config)
    return config


EXPORT_FIELDS = (
    "record_key",
    "student_uuid",
    "student_name",
    "assignment_uuid",
    "assignment_title",
    "status",
    "score",
    "max_score",
    "score_percent",
    "submitted_at",
)


def spreadsheet_value(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def serialize_rows(rows: list[dict], delimiter: str) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=EXPORT_FIELDS, delimiter=delimiter)
    writer.writeheader()
    for row in rows:
        writer.writerow({key: spreadsheet_value(value) for key, value in row.items()})
    return buffer.getvalue()


def plain_text(value: str, limit: int = 120) -> str:
    return " ".join(value.split()).replace("<", "＜")[:limit]


def format_rate(value: float | None) -> str:
    return f"{value:g}%" if value is not None else "—"


async def send_webhook(url: str, message: str) -> bool:
    try:
        async with httpx.AsyncClient(
            timeout=8, follow_redirects=False, trust_env=False
        ) as client:
            response = await client.post(
                validate_webhook_url(url),
                json={"msg_type": "text", "content": {"text": message}},
            )
            response.raise_for_status()
            result = response.json()
            return (
                isinstance(result, dict)
                and result.get("code", result.get("StatusCode")) == 0
            )
    except httpx.HTTPError, ValueError:
        return False


async def sync_summary(db: AsyncSession, course: Course, *, notify: bool) -> dict:
    config = await load_config(db, course, lock=notify)
    started_at = utc_timestamp()
    snapshot = await assignment_data(db, course)
    rows = [
        {
            "record_key": f"{student.user_uuid}:{assignment.assignment_uuid}",
            "student_uuid": student.user_uuid,
            "student_name": display_name(student),
            "assignment_uuid": assignment.assignment_uuid,
            "assignment_title": assignment.title,
            **assignment_cell(
                assignment,
                snapshot.submissions.get((assignment.id, student.id)),
                snapshot.max_scores.get(assignment.id, 0),
            ),
        }
        for student in snapshot.students.values()
        for assignment in snapshot.assignments
    ]
    summary = await build_dashboard(db, course, 14, assignment_snapshot=snapshot)
    kpis = summary["kpis"]
    delivery = "skipped"
    if notify and config and config.webhook_url:
        lines = [
            f"【课程学情 · 近 14 天】{plain_text(course.name)}",
            f"活跃：{kpis['active_students']} 人｜选课：{kpis['enrolled_students']} 人",
            f"估算学习时长：{kpis['total_learning_seconds'] / 60:g} 分钟",
            f"活动完成率：{format_rate(kpis['average_completion_rate'])}｜作业提交率："
            f"{format_rate(kpis['assignment_submission_rate'])}",
            f"待关注学生：{len(summary['at_risk_students'])} 人",
        ]
        if config.notify_new_submission:
            cutoff = datetime.fromisoformat(started_at)
            since = (
                datetime.fromisoformat(config.last_synced_at)
                if config.last_synced_at
                else cutoff - timedelta(days=14)
            )
            new_count = sum(
                since < datetime.fromisoformat(row["submitted_at"]) <= cutoff
                for row in rows
                if row["submitted_at"]
            )
            lines.append(f"新增作业提交：{new_count} 份")
        if config.notify_unanswered_discussion:
            lines.append(f"未回复讨论：{kpis['unanswered_discussions']} 条")
            threads = (
                await db.exec(
                    unanswered_discussions(course)
                    .where(Discussion.label == "question")
                    .order_by(Discussion.id.desc())
                    .limit(5)
                )
            ).all()
            lines.extend(f"• {plain_text(thread.title)}" for thread in threads)
        delivered = await send_webhook(config.webhook_url, "\n".join(lines))
        delivery = "sent" if delivered else "failed"
        config.last_sync_status = delivery
        if delivered:
            config.last_synced_at = started_at
        config.updated_at = utc_timestamp()
        await db.commit()
    return {
        "course_uuid": course.course_uuid,
        "delivery_status": delivery,
        "bitable_app_token": config.bitable_app_token if config else None,
        "bitable_table_id": config.bitable_table_id if config else None,
        "summary": kpis,
        "columns": EXPORT_FIELDS,
        "rows": rows,
        "tsv": serialize_rows(rows, "\t"),
        "csv": serialize_rows(rows, ","),
    }
