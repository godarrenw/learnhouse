"""Build the index and resolve the sources a learner can currently read."""

from itertools import chain

from sqlalchemy import delete, func, or_
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.courses.activities import Activity, ActivityTypeEnum
from src.db.courses.assignments import Assignment
from src.db.courses.chapter_activities import ChapterActivity
from src.db.courses.chapters import Chapter
from src.db.courses.course_chapters import CourseChapter
from src.db.courses.courses import Course
from src.db.ext.tutor import TutorChunk, utc_timestamp
from src.db.users import PublicUser
from src.services.courses.activities.pdf import get_activity_documents
from src.services.courses.locks import (
    batch_accessible_restricted_uuids,
    is_locked_for_user,
    is_org_admin,
)

from .retrieval import paragraphs, split_chunks, terms
from .schemas import IndexStatus


def _published_assignments(course: Course):
    return select(Assignment).where(
        Assignment.course_id == course.id,
        Assignment.org_id == course.org_id,
        Assignment.published.is_(True),
    )


def _published_sources(course: Course, *columns):
    # Chapters have no independent publish flag. The course/TOC links determine
    # chapter membership, and individual activities carry the publish flag.
    assignment_exists = (
        _published_assignments(course)
        .where(
            Assignment.activity_id == Activity.id, Assignment.chapter_id == Chapter.id
        )
        .exists()
    )
    return (
        select(*columns)
        .select_from(Activity)
        .join(ChapterActivity, ChapterActivity.activity_id == Activity.id)
        .join(Chapter, Chapter.id == ChapterActivity.chapter_id)
        .join(CourseChapter, CourseChapter.chapter_id == Chapter.id)
        .where(
            Activity.course_id == course.id,
            Activity.org_id == course.org_id,
            Activity.published.is_(True),
            ChapterActivity.course_id == course.id,
            ChapterActivity.org_id == course.org_id,
            Chapter.course_id == course.id,
            Chapter.org_id == course.org_id,
            CourseChapter.course_id == course.id,
            CourseChapter.org_id == course.org_id,
            or_(
                Activity.activity_type != ActivityTypeEnum.TYPE_ASSIGNMENT,
                assignment_exists,
            ),
        )
        .order_by(CourseChapter.order, Chapter.id, ChapterActivity.order, Activity.id)
    )


async def rebuild_index(db: AsyncSession, course: Course) -> IndexStatus:
    # Serialize concurrent rebuilds for this course in production (PostgreSQL).
    # The delete and insert commit together, so readers see a complete index.
    await db.exec(select(Course.id).where(Course.id == course.id).with_for_update())
    sources = (await db.exec(_published_sources(course, Activity, Chapter))).all()
    assignments: dict[tuple[int, int], list[str]] = {}
    assignment_rows = await db.execute(
        _published_assignments(course).with_only_columns(
            Assignment.activity_id,
            Assignment.chapter_id,
            Assignment.title,
            Assignment.description,
        )
    )
    for activity_id, chapter_id, title, description in assignment_rows:
        assignments.setdefault((activity_id, chapter_id), []).extend(
            (title, description)
        )

    timestamp = utc_timestamp()
    chunks: list[TutorChunk] = []
    seen: set[int] = set()
    for activity, chapter in sources:
        if activity.id in seen:
            continue
        seen.add(activity.id)
        details = activity.details or {}
        content = [details.get("description"), activity.content]
        if activity.activity_type == ActivityTypeEnum.TYPE_ASSIGNMENT:
            content = assignments.get((activity.id, chapter.id), [])
        elif activity.activity_type == ActivityTypeEnum.TYPE_DOCUMENT:
            document_content = activity.content or {}
            content.extend(
                (document_content.get("title"), document_content.get("description"))
            )
            for document in get_activity_documents(document_content, activity.name):
                if isinstance(document, dict) and document.get("name") != activity.name:
                    content.extend((document.get("name"), document.get("description")))
        for excerpt in split_chunks(
            chain(paragraphs(activity.name), paragraphs(content))
        ):
            keywords = terms(excerpt)
            keywords.update(terms(f"{chapter.name} {activity.name}"))
            chunks.append(
                TutorChunk(
                    org_id=course.org_id,
                    course_id=course.id,
                    activity_id=activity.id,
                    chapter_name=chapter.name,
                    activity_name=activity.name,
                    content_text=excerpt,
                    keywords_json=dict(keywords),
                    created_at=timestamp,
                    updated_at=timestamp,
                )
            )

    await db.execute(
        delete(TutorChunk).where(
            TutorChunk.course_id == course.id, TutorChunk.org_id == course.org_id
        )
    )
    db.add_all(chunks)
    await db.commit()
    return IndexStatus(
        chunk_count=len(chunks),
        activity_count=len({chunk.activity_id for chunk in chunks}),
        indexed_at=timestamp if chunks else None,
    )


async def index_status(db: AsyncSession, course: Course) -> IndexStatus:
    chunks, activities, latest = (
        await db.exec(
            select(
                func.count(TutorChunk.id),
                func.count(func.distinct(TutorChunk.activity_id)),
                func.max(TutorChunk.updated_at),
            ).where(
                TutorChunk.course_id == course.id, TutorChunk.org_id == course.org_id
            )
        )
    ).one()
    return IndexStatus(chunk_count=chunks, activity_count=activities, indexed_at=latest)


async def readable_sources(
    db: AsyncSession, course: Course, user: PublicUser
) -> dict[int, str]:
    rows = (
        await db.exec(
            _published_sources(
                course,
                Activity.id,
                Activity.activity_uuid,
                Activity.lock_type,
                Chapter.chapter_uuid,
                Chapter.lock_type,
            )
        )
    ).all()
    admin = await is_org_admin(user.id, course.org_id, db)
    candidates = [course.course_uuid]
    for _, activity_uuid, activity_lock, chapter_uuid, chapter_lock in rows:
        if activity_lock == "restricted":
            candidates.append(activity_uuid)
        if chapter_lock == "restricted":
            candidates.append(chapter_uuid)
    grants = (
        await batch_accessible_restricted_uuids(user.id, set(candidates), db)
        if not admin
        else set()
    )

    readable: dict[int, str] = {}
    seen: set[int] = set()
    lock_options = {"accessible_restricted_uuids": grants, "is_admin": admin}
    for activity_id, activity_uuid, activity_lock, chapter_uuid, chapter_lock in rows:
        if activity_id in seen:
            continue
        seen.add(activity_id)
        if not admin and course.course_uuid not in grants:
            if await is_locked_for_user(
                chapter_lock, chapter_uuid, course.org_id, user, db, **lock_options
            ):
                continue
            if await is_locked_for_user(
                activity_lock, activity_uuid, course.org_id, user, db, **lock_options
            ):
                continue
        readable[activity_id] = activity_uuid
    return readable
