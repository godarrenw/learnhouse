"""Course case library routes, ready for mounting under /ext/cases."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.ext.cases import (
    CaseDifficulty,
    CourseCaseCreate,
    CourseCaseRead,
    CourseCaseUpdate,
)
from src.db.users import PublicUser
from src.security.api_token_utils import get_authenticated_non_api_token_user
from src.services.ext import cases

router = APIRouter(
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Course or organization access denied"},
        404: {"description": "Course or case not found"},
    },
)

DB = Annotated[AsyncSession, Depends(get_db_session)]
CurrentUser = Annotated[PublicUser, Depends(get_authenticated_non_api_token_user)]


@router.get(
    "/list/{course_uuid}",
    response_model=list[CourseCaseRead],
    summary="List course cases",
    description="Filter by industry, difficulty or keyword. Only course editors can include drafts.",
)
async def api_list(
    request: Request,
    response: Response,
    course_uuid: str,
    db: DB,
    user: CurrentUser,
    include_drafts: bool = False,
    industry: Annotated[str | None, Query(max_length=80)] = None,
    difficulty: CaseDifficulty | None = None,
    keyword: Annotated[str | None, Query(max_length=200)] = None,
):
    response.headers["Cache-Control"] = "private, no-store"
    return await cases.list_cases(
        request,
        db,
        user,
        course_uuid,
        include_drafts=include_drafts,
        industry=industry,
        difficulty=difficulty,
        keyword=keyword,
    )


@router.post(
    "/create/{course_uuid}",
    response_model=CourseCaseRead,
    status_code=201,
    summary="Create a course case",
    description="Requires teacher and course update permissions.",
)
async def api_create(
    request: Request,
    course_uuid: str,
    payload: CourseCaseCreate,
    db: DB,
    user: CurrentUser,
):
    return await cases.create_case(request, db, user, course_uuid, payload)


@router.patch(
    "/{case_uuid}",
    response_model=CourseCaseRead,
    summary="Update a course case",
    description="Only fields supplied in the request are updated.",
)
async def api_update(
    request: Request,
    case_uuid: str,
    payload: CourseCaseUpdate,
    db: DB,
    user: CurrentUser,
):
    return await cases.update_case(request, db, user, case_uuid, payload)


@router.delete(
    "/{case_uuid}",
    status_code=204,
    summary="Delete a course case",
    description="Requires teacher and course update permissions.",
)
async def api_delete(request: Request, case_uuid: str, db: DB, user: CurrentUser):
    await cases.delete_case(request, db, user, case_uuid)


@router.post(
    "/seed-samples/{course_uuid}",
    response_model=list[CourseCaseRead],
    summary="Add sample case drafts",
    description="Create missing teaching templates and return only the newly created drafts.",
)
async def api_seed(request: Request, course_uuid: str, db: DB, user: CurrentUser):
    return await cases.seed_samples(request, db, user, course_uuid)
