"""Authorization and persistence for course cases."""

from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid4, uuid5

from fastapi import HTTPException, Request
from sqlalchemy import or_
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.courses.chapters import Chapter
from src.db.courses.courses import Course
from src.db.ext.cases import (
    CaseDifficulty,
    CourseCase,
    CourseCaseCreate,
    CourseCaseRead,
    CourseCaseUpdate,
)
from src.db.users import PublicUser
from src.routers.ext.deps import verify_teacher
from src.security.org_auth import require_org_membership
from src.security.rbac.resource_access import (
    AccessAction,
    AccessContext,
    check_resource_access,
)
from src.services.ext.cases.samples import SAMPLES


async def get_course(db: AsyncSession, course_uuid: str) -> Course:
    course = (
        await db.exec(select(Course).where(Course.course_uuid == course_uuid))
    ).one_or_none()
    if course is None:
        raise HTTPException(404, "Course not found")
    return course


async def _require_editor(
    request: Request, db: AsyncSession, user: PublicUser, course: Course
) -> None:
    await verify_teacher(user, course.org_id, db)
    await check_resource_access(
        request, db, user, course.course_uuid, AccessAction.UPDATE
    )


async def _get_editable_case(
    request: Request, db: AsyncSession, user: PublicUser, case_uuid: str
) -> tuple[CourseCase, Course]:
    row = (
        await db.exec(
            select(CourseCase, Course)
            .join(
                Course,
                (Course.id == CourseCase.course_id)
                & (Course.org_id == CourseCase.org_id),
            )
            .where(CourseCase.case_uuid == case_uuid)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Case not found")
    case, course = row
    await _require_editor(request, db, user, course)
    return case, course


async def _validate_chapter(
    db: AsyncSession, course: Course, chapter_id: int | None
) -> None:
    if chapter_id is None:
        return
    chapter = await db.get(Chapter, chapter_id)
    if (
        chapter is None
        or chapter.org_id != course.org_id
        or chapter.course_id != course.id
    ):
        raise HTTPException(422, "Chapter must belong to this course")


async def list_cases(
    request: Request,
    db: AsyncSession,
    user: PublicUser,
    course_uuid: str,
    *,
    include_drafts: bool = False,
    industry: str | None = None,
    difficulty: CaseDifficulty | None = None,
    keyword: str | None = None,
) -> list[CourseCase]:
    course = await get_course(db, course_uuid)
    await require_org_membership(user.id, course.org_id, db)
    await check_resource_access(
        request,
        db,
        user,
        course_uuid,
        AccessAction.READ,
        context=AccessContext.DASHBOARD,
    )
    if include_drafts:
        try:
            await _require_editor(request, db, user, course)
        except HTTPException as exc:
            if exc.status_code != 403:
                raise
            include_drafts = False

    query = select(CourseCase).where(
        CourseCase.course_id == course.id, CourseCase.org_id == course.org_id
    )
    if not include_drafts:
        query = query.where(CourseCase.published.is_(True))
    if industry:
        query = query.where(CourseCase.industry == industry.strip())
    if difficulty:
        query = query.where(CourseCase.difficulty == difficulty)
    if keyword and (term := keyword.strip()):
        query = query.where(
            or_(
                CourseCase.title.icontains(term, autoescape=True),
                CourseCase.summary.icontains(term, autoescape=True),
                CourseCase.problem_statement.icontains(term, autoescape=True),
            )
        )

    return list(
        (await db.exec(query.order_by(CourseCase.order_index, CourseCase.id))).all()
    )


def _make_case(course: Course, payload: CourseCaseCreate, case_uuid: str) -> CourseCase:
    timestamp = datetime.now(UTC).isoformat()
    return CourseCase(
        **payload.model_dump(),
        case_uuid=case_uuid,
        org_id=course.org_id,
        course_id=course.id,
        created_at=timestamp,
        updated_at=timestamp,
    )


async def create_case(
    request: Request,
    db: AsyncSession,
    user: PublicUser,
    course_uuid: str,
    payload: CourseCaseCreate,
) -> CourseCaseRead:
    course = await get_course(db, course_uuid)
    await _require_editor(request, db, user, course)
    await _validate_chapter(db, course, payload.chapter_id)
    case = _make_case(course, payload, f"case_{uuid4()}")
    db.add(case)
    await db.flush()
    result = CourseCaseRead.model_validate(case)
    await db.commit()
    return result


async def update_case(
    request: Request,
    db: AsyncSession,
    user: PublicUser,
    case_uuid: str,
    payload: CourseCaseUpdate,
) -> CourseCaseRead:
    case, course = await _get_editable_case(request, db, user, case_uuid)
    updates = payload.model_dump(exclude_unset=True)
    if "chapter_id" in updates:
        await _validate_chapter(db, course, payload.chapter_id)
    if updates:
        case.sqlmodel_update(updates)
        case.updated_at = datetime.now(UTC).isoformat()
        await db.flush()
    result = CourseCaseRead.model_validate(case)
    await db.commit()
    return result


async def delete_case(
    request: Request, db: AsyncSession, user: PublicUser, case_uuid: str
) -> None:
    case, _ = await _get_editable_case(request, db, user, case_uuid)
    await db.delete(case)
    await db.commit()


async def seed_samples(
    request: Request, db: AsyncSession, user: PublicUser, course_uuid: str
) -> list[CourseCaseRead]:
    course = await get_course(db, course_uuid)
    await _require_editor(request, db, user, course)
    # Serialize seed requests for the same course and preserve edits to earlier samples.
    await db.exec(select(Course.id).where(Course.id == course.id).with_for_update())
    sample_ids = {
        key: f"case_{uuid5(NAMESPACE_URL, f'learnhouse:{course_uuid}:case-sample:{key}')}"
        for key, _ in SAMPLES
    }
    existing = {
        case.case_uuid: case
        for case in (
            await db.exec(
                select(CourseCase).where(
                    CourseCase.course_id == course.id,
                    CourseCase.org_id == course.org_id,
                    CourseCase.case_uuid.in_(sample_ids.values()),
                )
            )
        ).all()
    }
    created = []
    for order, (key, fields) in enumerate(SAMPLES):
        case_uuid = sample_ids[key]
        if case_uuid not in existing:
            case = _make_case(
                course, CourseCaseCreate(order_index=order, **fields), case_uuid
            )
            db.add(case)
            created.append(case)
    await db.flush()
    results = [CourseCaseRead.model_validate(case) for case in created]
    await db.commit()
    return results
