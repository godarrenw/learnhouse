"""Authenticated course tutor endpoints, mounted under /ext/tutor."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.users import PublicUser
from src.security.api_token_utils import get_authenticated_non_api_token_user
from src.services.ext import tutor
from src.services.ext.tutor.index import rebuild_index
from src.services.ext.tutor.schemas import (
    AskRequest,
    AskResponse,
    FeedbackRequest,
    IndexStatus,
    Insights,
    InteractionRead,
)

router = APIRouter(tags=["ext"])


async def _tutor_user(
    user: PublicUser = Depends(get_authenticated_non_api_token_user),
) -> PublicUser:
    if not isinstance(user, PublicUser):
        raise HTTPException(403, "A signed-in user is required")
    return user


@router.post(
    "/index/{course_uuid}",
    summary="Rebuild the course tutor index",
    description="Index published course activities. Requires teacher and course update permissions.",
    responses={403: {"description": "Course update permission required"}},
)
async def api_index(
    request: Request,
    course_uuid: str,
    db: AsyncSession = Depends(get_db_session),
    user: PublicUser = Depends(_tutor_user),
) -> IndexStatus:
    course = await tutor.authorize_course(db, request, user, course_uuid, teacher=True)
    return await rebuild_index(db, course)


@router.post(
    "/ask/{course_uuid}",
    summary="Ask the course tutor",
    description="Retrieve accessible course material and save a private tutoring interaction.",
    responses={403: {"description": "Course or activity is not readable"}},
)
async def api_ask(
    request: Request,
    course_uuid: str,
    body: AskRequest,
    db: AsyncSession = Depends(get_db_session),
    user: PublicUser = Depends(_tutor_user),
) -> AskResponse:
    course = await tutor.authorize_course(db, request, user, course_uuid)
    return await tutor.ask(db, course, user, body)


@router.post(
    "/feedback/{interaction_uuid}",
    summary="Rate a tutor answer",
    description="Set or revise feedback on an interaction owned by the signed-in learner.",
    responses={403: {"description": "Interaction belongs to another learner"}},
)
async def api_feedback(
    request: Request,
    interaction_uuid: str,
    body: FeedbackRequest,
    db: AsyncSession = Depends(get_db_session),
    user: PublicUser = Depends(_tutor_user),
) -> InteractionRead:
    return await tutor.submit_feedback(
        db, request, user, interaction_uuid, body.helpful
    )


@router.get(
    "/history/{course_uuid}",
    summary="Read your recent tutor history",
    description="Return the signed-in learner's 20 most recent questions in this course.",
    responses={403: {"description": "Course read permission required"}},
)
async def api_history(
    request: Request,
    course_uuid: str,
    db: AsyncSession = Depends(get_db_session),
    user: PublicUser = Depends(_tutor_user),
) -> list[InteractionRead]:
    course = await tutor.authorize_course(db, request, user, course_uuid)
    return await tutor.history(db, course, user)


@router.get(
    "/insights/{course_uuid}",
    summary="Read course tutor insights",
    description="Return index status and course-wide question and feedback statistics.",
    responses={403: {"description": "Course update permission required"}},
)
async def api_insights(
    request: Request,
    course_uuid: str,
    db: AsyncSession = Depends(get_db_session),
    user: PublicUser = Depends(_tutor_user),
) -> Insights:
    course = await tutor.authorize_course(db, request, user, course_uuid, teacher=True)
    return await tutor.insights(db, course)
