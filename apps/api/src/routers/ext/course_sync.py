"""Teacher-only preview and apply endpoints. Mount under /ext/course-sync."""

from collections import OrderedDict
from dataclasses import dataclass
from secrets import token_urlsafe
from time import monotonic
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.courses.courses import Course
from src.db.users import PublicUser
from src.routers.ext.deps import verify_teacher
from src.security.api_token_utils import get_authenticated_non_api_token_user
from src.security.rbac import AccessAction, check_resource_access
from src.services.ext.course_sync import executor
from src.services.ext.course_sync.executor import Selection, SyncPlan, SyncResult
from src.services.ext.course_sync.git_source import read_git
from src.services.ext.course_sync.parser import (
    MAX_UNCOMPRESSED_BYTES,
    MAX_ZIP_BYTES,
    MAX_ZIP_ENTRIES,
    SourceSnapshot,
    SyncError,
    read_zip,
)

router = APIRouter()
CACHE_TTL = 30 * 60
CACHE_ENTRIES = 24


class GitPreview(BaseModel):
    repo_url: str = Field(min_length=1, max_length=2048)
    branch: str | None = Field(default=None, min_length=1, max_length=255)
    subdir: str | None = Field(default=None, max_length=1024)


class PreviewResponse(SyncPlan):
    plan_token: str


class ApplyRequest(BaseModel):
    plan_token: str = Field(min_length=1, max_length=128)
    items: list[Selection] = Field(min_length=1, max_length=MAX_ZIP_ENTRIES)
    publish: bool = False


@dataclass
class CachedSource:
    expires: float
    owner: tuple[int, str]
    source: SourceSnapshot
    size: int


# The standard API deployment has one worker. Keep only the exact bytes that
# were previewed, so apply never re-fetches a branch or trusts client paths.
_cache: OrderedDict[str, CachedSource] = OrderedDict()


def _expire() -> None:
    now = monotonic()
    while _cache and next(iter(_cache.values())).expires <= now:
        _cache.popitem(last=False)


def _remember(source: SourceSnapshot, owner: tuple[int, str]) -> str:
    _expire()
    size = source.size
    while _cache and (
        len(_cache) >= CACHE_ENTRIES
        or sum(plan.size for plan in _cache.values()) + size > MAX_UNCOMPRESSED_BYTES
    ):
        _cache.popitem(last=False)
    token = token_urlsafe(32)
    _cache[token] = CachedSource(monotonic() + CACHE_TTL, owner, source, size)
    return token


def _restore(token: str, owner: tuple[int, str]) -> SourceSnapshot:
    _expire()
    plan = _cache.get(token)
    if plan is None or plan.owner != owner:
        raise HTTPException(
            404, "Preview expired or unavailable. Generate a new preview."
        )
    return plan.source


@dataclass
class CourseAccess:
    course: Course
    user: PublicUser
    db: AsyncSession

    @property
    def owner(self) -> tuple[int, str]:
        return self.user.id, self.course.course_uuid


async def _course_access(
    request: Request,
    course_uuid: str,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    user: Annotated[PublicUser, Depends(get_authenticated_non_api_token_user)],
) -> CourseAccess:
    course = (
        await db.exec(select(Course).where(Course.course_uuid == course_uuid))
    ).first()
    if course is None:
        raise HTTPException(404, "Course not found")
    await verify_teacher(user, course.org_id, db)
    await check_resource_access(
        request, db, user, course.course_uuid, AccessAction.UPDATE
    )
    return CourseAccess(course, user, db)


async def _preview(access: CourseAccess, loader, *args) -> PreviewResponse:
    try:
        source = await run_in_threadpool(loader, *args)
        plan = await executor.preview(access.db, access.course, source)
    except SyncError as exc:
        raise HTTPException(400, str(exc)) from exc
    return PreviewResponse(
        **plan.model_dump(), plan_token=_remember(source, access.owner)
    )


PREVIEW_ERRORS = {
    400: {"description": "Invalid course source"},
    403: {"description": "Course update permission is required"},
    404: {"description": "Course not found"},
}


@router.post(
    "/preview-zip/{course_uuid}",
    summary="Preview a course ZIP",
    description="Read an IDSR layout and return a chapter-by-chapter diff and a temporary apply token.",
    responses={**PREVIEW_ERRORS, 413: {"description": "ZIP too large"}},
)
async def preview_zip(
    file: Annotated[UploadFile, File()],
    access: Annotated[CourseAccess, Depends(_course_access)],
) -> PreviewResponse:
    data = await file.read(MAX_ZIP_BYTES + 1)
    if len(data) > MAX_ZIP_BYTES:
        raise HTTPException(413, "ZIP exceeds the upload size limit")
    return await _preview(access, read_zip, data)


@router.post(
    "/preview-git/{course_uuid}",
    summary="Preview a public Git repository",
    description="Fetch an HTTPS repository and preview its default branch or a specified branch and subdirectory.",
    responses=PREVIEW_ERRORS,
)
async def preview_git(
    body: GitPreview, access: Annotated[CourseAccess, Depends(_course_access)]
) -> PreviewResponse:
    return await _preview(access, read_git, body.repo_url, body.branch, body.subdir)


@router.post(
    "/apply/{course_uuid}",
    summary="Apply selected course files",
    description="Import selected files from a preview into the current course. Imported activities default to drafts.",
    responses={
        **PREVIEW_ERRORS,
        404: {"description": "Course or preview unavailable"},
        409: {"description": "Conflicting destination activity"},
    },
)
async def apply_plan(
    request: Request,
    body: ApplyRequest,
    access: Annotated[CourseAccess, Depends(_course_access)],
) -> SyncResult:
    source = _restore(body.plan_token, access.owner)
    try:
        return await executor.apply(
            request,
            access.db,
            access.course,
            access.user.id,
            source,
            body.items,
            body.publish,
        )
    except SyncError as exc:
        raise HTTPException(400, str(exc)) from exc
