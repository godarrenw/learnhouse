"""Preview and apply course imports against LearnHouse's native course models."""

import hashlib
import io
import json
import logging
import mimetypes
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette.datastructures import Headers

from src.db.courses.activities import Activity, ActivitySubTypeEnum, ActivityTypeEnum
from src.db.courses.activity_versions import ActivityVersion
from src.db.courses.assignments import Assignment, GradingTypeEnum
from src.db.courses.blocks import Block, BlockRead, BlockTypeEnum
from src.db.courses.chapter_activities import ChapterActivity
from src.db.courses.chapters import Chapter
from src.db.courses.course_chapters import CourseChapter
from src.db.courses.courses import Course
from src.db.organizations import Organization
from src.services.blocks.utils.upload_files import upload_file_and_return_file_object
from src.services.courses.activities.pdf import upload_document_items
from src.services.courses.activities.uploads.pdfs import HTML_DOCUMENT_DIRECTORY
from src.services.courses.activities.versioning import MAX_ACTIVITY_VERSIONS
from src.services.courses.transfer.storage_utils import delete_storage_file
from src.services.ext.content_tools import avatar, markdown
from src.services.ext.content_tools.activities import resolve_avatar_page_url
from src.services.ext.content_tools.embeds import EmbedError

from .parser import (
    IMAGE_EXTS,
    Category,
    SourceItem,
    SourceSnapshot,
    SyncError,
    read_text,
)

logger = logging.getLogger(__name__)
PAGE = (ActivityTypeEnum.TYPE_DYNAMIC, ActivitySubTypeEnum.SUBTYPE_DYNAMIC_PAGE)
DOCUMENT = (ActivityTypeEnum.TYPE_DOCUMENT, ActivitySubTypeEnum.SUBTYPE_DOCUMENT_PDF)
TYPES = {
    "knowledge": PAGE,
    "avatar": PAGE,
    "pdf": DOCUMENT,
    "html": DOCUMENT,
    "assignment": (
        ActivityTypeEnum.TYPE_ASSIGNMENT,
        ActivitySubTypeEnum.SUBTYPE_ASSIGNMENT_ANY,
    ),
}
VIDEO_PLAYERS = {
    "player.bilibili.com",
    "www.youtube.com",
    "www.youtube-nocookie.com",
    "player.vimeo.com",
}
Action = Literal["create", "update", "skip"]


class PlanEntry(BaseModel):
    source_path: str
    content_hash: str
    chapter_name: str
    activity_name: str
    category: Category
    action: Action
    reason: Literal["unchanged", "ambiguous", "incompatible", "duplicate"] | None = None


class PlanChapter(BaseModel):
    name: str
    entries: list[PlanEntry]


class SyncPlan(BaseModel):
    chapters: list[PlanChapter]
    ignored: list[str]


class Selection(BaseModel):
    source_path: str = Field(min_length=1, max_length=1024)
    chapter_name: str | None = Field(default=None, min_length=1, max_length=200)


class SyncedActivity(BaseModel):
    source_path: str
    chapter_name: str
    activity_name: str
    activity_uuid: str
    action: Action
    href: str
    warnings: list[str] = Field(default_factory=list)


class SyncResult(BaseModel):
    chapters_created: int = 0
    created: int = 0
    updated: int = 0
    skipped: int = 0
    links: list[SyncedActivity] = Field(default_factory=list)


@dataclass
class CourseIndex:
    chapters: dict[str, list[Chapter]]
    activities: dict[tuple[str, str], list[Activity]]
    assignments: dict[int, list[Assignment]]
    links: Counter[int]
    chapter_order: int
    activity_order: dict[int, int]


async def _course_index(
    db: AsyncSession, course: Course, lock: bool = False
) -> CourseIndex:
    chapter_rows = await db.execute(
        select(Chapter, CourseChapter.order)
        .join(CourseChapter, CourseChapter.chapter_id == Chapter.id)
        .where(
            CourseChapter.course_id == course.id,
            CourseChapter.org_id == course.org_id,
            Chapter.course_id == course.id,
            Chapter.org_id == course.org_id,
        )
    )
    chapters = defaultdict(list)
    chapter_order = 0
    for chapter, order in chapter_rows:
        if chapter not in chapters[chapter.name]:
            chapters[chapter.name].append(chapter)
        chapter_order = max(chapter_order, order)

    statement = (
        select(Activity, ChapterActivity.chapter_id, ChapterActivity.order)
        .join(ChapterActivity, ChapterActivity.activity_id == Activity.id)
        .where(
            ChapterActivity.course_id == course.id,
            ChapterActivity.org_id == course.org_id,
            Activity.course_id == course.id,
            Activity.org_id == course.org_id,
        )
    )
    if lock:
        statement = statement.order_by(Activity.id).with_for_update(of=Activity)
    activity_rows = await db.execute(statement)
    chapter_names = {
        chapter.id: name for name, matches in chapters.items() for chapter in matches
    }
    activities = defaultdict(list)
    activity_order = defaultdict(int)
    links = Counter()
    for activity, chapter_id, order in activity_rows:
        links[activity.id] += 1
        activity_order[chapter_id] = max(activity_order[chapter_id], order)
        if chapter_id in chapter_names:
            activities[chapter_names[chapter_id], activity.name].append(activity)

    assignments = defaultdict(list)
    for assignment in (
        await db.exec(
            select(Assignment).where(
                Assignment.course_id == course.id,
                Assignment.org_id == course.org_id,
            )
        )
    ).all():
        assignments[assignment.activity_id].append(assignment)

    return CourseIndex(
        chapters, activities, assignments, links, chapter_order, activity_order
    )


def _match(index: CourseIndex, item: SourceItem, chapter: str):
    chapters = index.chapters.get(chapter, [])
    matches = index.activities.get((chapter, item.name), [])
    if len(chapters) > 1 or len(matches) > 1:
        return None, "ambiguous"
    if not matches:
        return None, None
    activity = matches[0]
    if index.links[activity.id] > 1:
        return None, "ambiguous"
    imported = (activity.extra_metadata or {}).get("course_sync", {})
    if (activity.activity_type, activity.activity_sub_type) != TYPES[item.category] or (
        isinstance(imported, dict)
        and imported.get("category", item.category) != item.category
    ):
        return None, "incompatible"
    if item.category == "assignment":
        assignments = index.assignments.get(activity.id, [])
        if len(assignments) > 1 or (
            assignments and assignments[0].chapter_id != chapters[0].id
        ):
            return None, "ambiguous"
    return activity, None


def _json_hash(value) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


def _unchanged(
    item: SourceItem,
    activity: Activity,
    assignment: Assignment | None,
    avatar_url: str | None,
) -> bool:
    metadata = (activity.extra_metadata or {}).get("course_sync")
    if (
        not isinstance(metadata, dict)
        or metadata.get("fingerprint") != item.fingerprint
    ):
        return False
    if item.category == "assignment":
        return assignment is not None and assignment.description == read_text(
            item.data, item.path
        )
    return metadata.get("rendered_hash") == _json_hash(activity.content) and (
        item.category != "avatar" or metadata.get("avatar_page_url") == avatar_url
    )


async def _avatar_url(
    db: AsyncSession, course: Course, items: list[SourceItem]
) -> str | None:
    if any(item.category == "avatar" for item in items):
        return (await resolve_avatar_page_url(db, course.org_id))["page_url"]
    return None


async def preview(db: AsyncSession, course: Course, source: SourceSnapshot) -> SyncPlan:
    index = await _course_index(db, course)
    avatar_url = await _avatar_url(db, course, source.items)
    duplicates = Counter((item.chapter, item.name) for item in source.items)
    groups = defaultdict(list)
    for item in source.items:
        activity, problem = _match(index, item, item.chapter)
        reason = "duplicate" if duplicates[item.chapter, item.name] > 1 else problem
        if reason:
            action = "skip"
        elif activity is None:
            action = "create"
        elif _unchanged(item, activity, _assignment(index, activity), avatar_url):
            action, reason = "skip", "unchanged"
        else:
            action = "update"
        groups[item.chapter].append(
            PlanEntry(
                source_path=item.path,
                content_hash=item.content_hash,
                chapter_name=item.chapter,
                activity_name=item.name,
                category=item.category,
                action=action,
                reason=reason,
            )
        )
    return SyncPlan(
        chapters=[
            PlanChapter(name=name, entries=entries) for name, entries in groups.items()
        ],
        ignored=source.ignored,
    )


def _assignment(index: CourseIndex, activity: Activity) -> Assignment | None:
    rows = index.assignments.get(activity.id)
    return rows[0] if rows else None


def _upload(name: str, data: bytes) -> UploadFile:
    return UploadFile(
        io.BytesIO(data),
        size=len(data),
        filename=name,
        headers=Headers(
            {
                "content-type": mimetypes.guess_type(name.lower())[0]
                or "application/octet-stream"
            }
        ),
    )


def _safe_knowledge_embeds(doc: dict, warnings: list[str]) -> dict:
    # The editor's URL iframe does not have a sandbox. Keep known video
    # players and turn other repository-supplied embeds into ordinary links.
    for index, node in enumerate(doc["content"]):
        if node["type"] != "blockEmbed":
            continue
        url = node["attrs"]["embedUrl"]
        try:
            parsed = urlsplit(url)
            valid = (
                parsed.scheme in {"http", "https"}
                and parsed.hostname
                and not parsed.username
                and not parsed.password
                and "\\" not in url
                and not any(char.isspace() or ord(char) < 32 for char in url)
            )
        except ValueError:
            valid = False
        if (
            valid
            and parsed.scheme == "https"
            and parsed.hostname in VIDEO_PLAYERS
            and parsed.netloc == parsed.hostname
        ):
            continue
        text = {"type": "text", "text": url}
        if valid:
            text["marks"] = [{"type": "link", "attrs": {"href": url}}]
        doc["content"][index] = {"type": "paragraph", "content": [text]}
        warnings.append(
            "An unrecognized embedded player was converted to text or a link."
        )
    return doc


async def _page_content(
    request: Request,
    db: AsyncSession,
    activity: Activity,
    item: SourceItem,
    org_uuid: str,
    course_uuid: str,
    stamp: str,
    uploaded: list[str],
    warnings: list[str],
) -> dict:
    image_blocks = {}
    for source, data in item.images.items():
        block_uuid = f"block_{uuid4()}"
        # Reuse the editor's validated upload and block format inside this transaction.
        file = _upload(PurePosixPath(source).name, data)
        image = await upload_file_and_return_file_object(
            request,
            file,
            activity.activity_uuid,
            block_uuid,
            [extension[1:] for extension in IMAGE_EXTS],
            "imageBlock",
            org_uuid,
            course_uuid,
        )
        uploaded.append(
            f"content/orgs/{org_uuid}/courses/{course_uuid}/activities/{activity.activity_uuid}"
            f"/dynamic/blocks/imageBlock/{block_uuid}/{image.file_id}.{image.file_format}"
        )
        block = Block(
            activity_id=activity.id,
            course_id=activity.course_id,
            org_id=activity.org_id,
            block_type=BlockTypeEnum.BLOCK_IMAGE,
            content=image.model_dump(),
            block_uuid=block_uuid,
            creation_date=stamp,
            update_date=stamp,
        )
        db.add(block)
        await db.flush()
        image_blocks[source] = BlockRead.model_validate(block).model_dump()
    doc = markdown.md_to_tiptap(
        read_text(item.data, item.path), image_blocks=image_blocks, warnings=warnings
    )
    return _safe_knowledge_embeds(doc, warnings)


async def _render(
    request: Request,
    db: AsyncSession,
    course: Course,
    org_uuid: str,
    activity: Activity,
    item: SourceItem,
    avatar_url: str | None,
    stamp: str,
    uploaded: list[str],
    warnings: list[str],
) -> dict:
    if item.category == "knowledge":
        return await _page_content(
            request,
            db,
            activity,
            item,
            org_uuid,
            course.course_uuid,
            stamp,
            uploaded,
            warnings,
        )
    if item.category == "avatar":
        built = avatar.build_url(
            read_text(item.data, item.path), avatar_url, title=item.name
        )
        return {"type": "doc", "content": [avatar.embed_node(built["url"])]}
    if item.category in {"pdf", "html"}:
        file = _upload(PurePosixPath(item.path).name, item.data)
        documents = await upload_document_items(
            [file], activity.activity_uuid, org_uuid, course.course_uuid
        )
        filename = documents[0]["filename"]
        folder = HTML_DOCUMENT_DIRECTORY if item.category == "html" else "documentpdf"
        uploaded.append(
            f"content/orgs/{org_uuid}/courses/{course.course_uuid}/activities/{activity.activity_uuid}/{folder}/{filename}"
        )
        return {"filename": filename, "documents": documents}
    return activity.content


async def _save_version(db, activity, content, user_id, now):
    if activity.content == content:
        return
    if activity.content:
        db.add(
            ActivityVersion(
                activity_id=activity.id,
                org_id=activity.org_id,
                version_number=activity.current_version,
                content=activity.content,
                created_by_id=user_id,
                created_at=now.replace(tzinfo=None),
            )
        )
        activity.current_version += 1
        old_versions = await db.exec(
            select(ActivityVersion)
            .where(ActivityVersion.activity_id == activity.id)
            .order_by(ActivityVersion.version_number.desc())
            .offset(MAX_ACTIVITY_VERSIONS - 1)
        )
        for version in old_versions.all():
            await db.delete(version)
    activity.last_modified_by_id = user_id
    activity.content = content


async def apply(
    request: Request,
    db: AsyncSession,
    course: Course,
    user_id: int,
    source: SourceSnapshot,
    selected: list[Selection],
    publish: bool = False,
) -> SyncResult:
    sources = {item.path: item for item in source.items}
    targets = {}
    for selection in selected:
        item = sources.get(selection.source_path)
        if item is None or item.path in targets:
            raise SyncError("Selection must contain distinct paths from the preview")
        chapter = (
            selection.chapter_name
            if selection.chapter_name is not None
            else item.chapter
        ).strip()
        if not chapter or any(ord(char) < 32 for char in chapter):
            raise SyncError("Invalid target chapter name")
        targets[item.path] = chapter
    if not targets:
        raise SyncError("Select at least one item")
    if len({(chapter, sources[path].name) for path, chapter in targets.items()}) != len(
        targets
    ):
        raise SyncError(
            "Multiple selected files target the same activity. Choose different chapters or select one file."
        )

    # A course row lock serializes imports from separate workers, including a
    # retry of the same preview. Use one commit for chapters, links and content.
    locked_course = (
        await db.exec(select(Course).where(Course.id == course.id).with_for_update())
    ).first()
    if locked_course is None:
        raise HTTPException(404, "Course not found")
    index = await _course_index(db, course, lock=True)
    org_uuid = (
        await db.exec(
            select(Organization.org_uuid).where(Organization.id == course.org_id)
        )
    ).one()
    items = [item for item in source.items if item.path in targets]
    avatar_url = await _avatar_url(db, course, items)

    matches = {}
    for item in items:
        activity, problem = _match(index, item, targets[item.path])
        if problem:
            raise HTTPException(
                409, f"Target activity is {problem}: {targets[item.path]} / {item.name}"
            )
        matches[item.path] = activity

    now = datetime.now(UTC)
    stamp = now.isoformat()
    result = SyncResult()
    uploaded = []
    try:
        for item in items:
            name = targets[item.path]
            if name not in index.chapters:
                chapter = Chapter(
                    name=name,
                    course_id=course.id,
                    org_id=course.org_id,
                    chapter_uuid=f"chapter_{uuid4()}",
                    creation_date=stamp,
                    update_date=stamp,
                )
                db.add(chapter)
                await db.flush()
                index.chapter_order += 1
                db.add(
                    CourseChapter(
                        chapter_id=chapter.id,
                        course_id=course.id,
                        org_id=course.org_id,
                        order=index.chapter_order,
                        creation_date=stamp,
                        update_date=stamp,
                    )
                )
                index.chapters[name] = [chapter]
                result.chapters_created += 1
            chapter = index.chapters[name][0]
            activity = matches[item.path]
            action = "update"
            if activity is None:
                activity_type, subtype = TYPES[item.category]
                activity = Activity(
                    course_id=course.id,
                    org_id=course.org_id,
                    name=item.name,
                    activity_uuid=f"activity_{uuid4()}",
                    activity_type=activity_type,
                    activity_sub_type=subtype,
                    content={},
                    details={},
                    creation_date=stamp,
                    update_date=stamp,
                )
                db.add(activity)
                await db.flush()
                index.activity_order[chapter.id] += 1
                db.add(
                    ChapterActivity(
                        chapter_id=chapter.id,
                        activity_id=activity.id,
                        course_id=course.id,
                        org_id=course.org_id,
                        order=index.activity_order[chapter.id],
                        creation_date=stamp,
                        update_date=stamp,
                    )
                )
                action = "create"

            assignment = _assignment(index, activity)
            same_content = _unchanged(item, activity, assignment, avatar_url)
            warnings = []
            if not same_content:
                content = await _render(
                    request,
                    db,
                    course,
                    org_uuid,
                    activity,
                    item,
                    avatar_url,
                    stamp,
                    uploaded,
                    warnings,
                )
                await _save_version(db, activity, content, user_id, now)
                activity.extra_metadata = {
                    **(activity.extra_metadata or {}),
                    "course_sync": {
                        "category": item.category,
                        "fingerprint": item.fingerprint,
                        "rendered_hash": _json_hash(content),
                        **(
                            {"avatar_page_url": avatar_url}
                            if item.category == "avatar"
                            else {}
                        ),
                    },
                }

            if (
                same_content
                and activity.published == publish
                and (assignment is None or assignment.published == publish)
            ):
                action = "skip"
                result.skipped += 1
            else:
                activity.published = publish
                activity.update_date = stamp
                if item.category == "assignment":
                    if assignment is None:
                        assignment = Assignment(
                            title=item.name,
                            description="",
                            grading_type=GradingTypeEnum.NUMERIC,
                            org_id=course.org_id,
                            course_id=course.id,
                            chapter_id=chapter.id,
                            activity_id=activity.id,
                            assignment_uuid=f"assignment_{uuid4()}",
                            creation_date=stamp,
                        )
                    assignment.description = read_text(item.data, item.path)
                    assignment.published = publish
                    assignment.update_date = stamp
                    db.add(assignment)
                if action == "create":
                    result.created += 1
                else:
                    result.updated += 1

            course_id = course.course_uuid.removeprefix("course_")
            activity_id = activity.activity_uuid.removeprefix("activity_")
            result.links.append(
                SyncedActivity(
                    source_path=item.path,
                    chapter_name=name,
                    activity_name=activity.name,
                    activity_uuid=activity.activity_uuid,
                    action=action,
                    warnings=warnings,
                    href=f"/course/{course_id}/activity/{activity_id}",
                )
            )
        await db.commit()
    except BaseException as error:
        await db.rollback()
        for path in uploaded:
            try:
                await run_in_threadpool(delete_storage_file, path)
            except Exception:
                logger.exception("Could not remove a failed course sync upload")
        if isinstance(error, (avatar.AvatarError, EmbedError)):
            raise SyncError(f"{item.path}: {error}") from error
        raise
    return result
