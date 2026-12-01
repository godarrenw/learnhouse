"""Student events and teacher-only course analytics and Feishu tools.

Mount under /ext/analytics through the extension registry.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.users import PublicUser
from src.security.api_token_utils import get_authenticated_non_api_token_user
from src.services.ext.analytics import (
    EventInput,
    authorized_course,
    record_learning_event,
)
from src.services.ext.analytics.dashboard import build_dashboard
from src.services.ext.analytics.feishu import (
    FeishuConfigRead,
    FeishuSettings,
    load_config,
    save_config,
    sync_summary,
)

router = APIRouter()
Db = Annotated[AsyncSession, Depends(get_db_session)]
User = Annotated[PublicUser, Depends(get_authenticated_non_api_token_user)]


@router.post(
    "/events/{course_uuid}",
    status_code=201,
    summary="Record a learning event",
    responses={403: {"description": "Course access denied"}},
)
async def api_record_event(
    request: Request,
    course_uuid: str,
    body: EventInput,
    db: Db,
    user: User,
):
    """Record a view, visible-page heartbeat or activity completion for the caller."""
    course = await authorized_course(db, request, user, course_uuid, "read")
    event = await record_learning_event(db, course, user, body)
    return {"id": event.id, "created_at": event.created_at}


@router.get(
    "/dashboard/{course_uuid}",
    summary="Read course analytics",
    responses={403: {"description": "Course update access denied"}},
)
async def api_dashboard(
    request: Request,
    response: Response,
    course_uuid: str,
    db: Db,
    user: User,
    days: Annotated[int, Query(ge=1, le=90)] = 14,
    org_id: int | None = None,
):
    """Aggregate live learning activity, completion, assignments and student alerts."""
    course = await authorized_course(db, request, user, course_uuid, "update", org_id)
    response.headers["Cache-Control"] = "no-store"
    return await build_dashboard(db, course, days)


@router.get(
    "/feishu/{course_uuid}",
    response_model=FeishuConfigRead,
    summary="Read Feishu settings",
    responses={403: {"description": "Course update access denied"}},
)
async def api_get_feishu(
    request: Request,
    response: Response,
    course_uuid: str,
    db: Db,
    user: User,
    org_id: int | None = None,
):
    """Read the webhook and Bitable settings for one course."""
    course = await authorized_course(db, request, user, course_uuid, "update", org_id)
    response.headers["Cache-Control"] = "no-store"
    return await load_config(db, course) or FeishuConfigRead()


@router.put(
    "/feishu/{course_uuid}",
    response_model=FeishuConfigRead,
    summary="Save Feishu settings",
    responses={403: {"description": "Course update access denied"}},
)
async def api_save_feishu(
    request: Request,
    response: Response,
    course_uuid: str,
    body: FeishuSettings,
    db: Db,
    user: User,
    org_id: int | None = None,
):
    """Save validated course webhook and Bitable target settings."""
    course = await authorized_course(db, request, user, course_uuid, "update", org_id)
    response.headers["Cache-Control"] = "no-store"
    return await save_config(db, course, body)


@router.post(
    "/feishu/{course_uuid}/sync-summary",
    summary="Export submissions and send a Feishu summary",
    responses={403: {"description": "Course update access denied"}},
)
async def api_sync_summary(
    request: Request,
    response: Response,
    course_uuid: str,
    db: Db,
    user: User,
    notify: bool = True,
    org_id: int | None = None,
):
    """Return Bitable-compatible rows, TSV and CSV, with optional webhook delivery."""
    course = await authorized_course(db, request, user, course_uuid, "update", org_id)
    response.headers["Cache-Control"] = "no-store"
    return await sync_summary(db, course, notify=notify)
