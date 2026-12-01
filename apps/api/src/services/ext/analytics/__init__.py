"""Authorization and event ingestion for course analytics."""

from typing import Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.courses.activities import Activity
from src.db.courses.courses import Course
from src.db.ext.analytics import LearningEvent
from src.db.users import PublicUser
from src.routers.ext.deps import verify_teacher
from src.security.rbac.rbac import authorization_verify_based_on_roles_and_authorship
from src.services.ext.learning.common import resolve_course


class EventInput(BaseModel):
    activity_uuid: str | None = Field(default=None, min_length=1, max_length=128)
    event_type: Literal["view", "heartbeat", "complete"]
    duration_seconds: int = Field(default=0, ge=0, le=300, strict=True)


async def authorized_course(
    db: AsyncSession,
    request: Request,
    user: PublicUser,
    course_uuid: str,
    action: Literal["read", "update"],
    org_id: int | None = None,
) -> Course:
    course = await resolve_course(db, course_uuid)
    if org_id is not None and org_id != course.org_id:
        raise HTTPException(403, "Course belongs to another organization")
    if action == "update":
        await verify_teacher(user, course.org_id, db)
    await authorization_verify_based_on_roles_and_authorship(
        request, user.id, action, course_uuid, db
    )
    return course


async def record_learning_event(
    db: AsyncSession, course: Course, user: PublicUser, body: EventInput
) -> LearningEvent:
    activity_id = None
    if body.activity_uuid is not None:
        activity = (
            await db.exec(
                select(Activity).where(
                    Activity.activity_uuid == body.activity_uuid,
                    Activity.course_id == course.id,
                    Activity.org_id == course.org_id,
                )
            )
        ).first()
        if activity is None:
            raise HTTPException(404, "Activity not found in this course")
        activity_id = activity.id
    if body.event_type == "complete" and activity_id is None:
        raise HTTPException(422, "Completion requires an activity")
    event = LearningEvent(
        org_id=course.org_id,
        course_id=course.id,
        activity_id=activity_id,
        user_id=user.id,
        event_type=body.event_type,
        duration_seconds=body.duration_seconds if body.event_type == "heartbeat" else 0,
    )
    db.add(event)
    await db.commit()
    await db.refresh(event)
    return event
