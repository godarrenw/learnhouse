from collections import defaultdict
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException, Request
from sqlalchemy import delete, or_
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.courses.activities import Activity
from src.db.courses.chapter_activities import ChapterActivity
from src.db.courses.chapters import Chapter
from src.db.courses.course_chapters import CourseChapter
from src.db.courses.courses import Course
from src.db.ext.knowledge import (
    KnowledgeActivityOption,
    KnowledgeBootstrapRead,
    KnowledgeChapterStats,
    KnowledgeEdge,
    KnowledgeEdgeCreate,
    KnowledgeEdgeRead,
    KnowledgeGraphRead,
    KnowledgeNode,
    KnowledgeNodeCreate,
    KnowledgeNodeRead,
    KnowledgeNodeUpdate,
)
from src.db.trail_steps import TrailStep
from src.db.users import PublicUser
from src.routers.ext.deps import verify_teacher
from src.security.rbac import AccessAction, check_resource_access
from src.services.courses.chapters import get_course_chapters

CHAPTER_SPACING = 260
NODE_SPACING = 102


def _now() -> str:
    return datetime.now(UTC).isoformat()


async def authorize_course(
    request: Request,
    db: AsyncSession,
    user: PublicUser,
    course_uuid: str,
    *,
    teacher: bool = False,
) -> Course:
    course = (
        await db.exec(select(Course).where(Course.course_uuid == course_uuid))
    ).first()
    if course is None:
        raise HTTPException(404, "Course not found")
    if teacher:
        await verify_teacher(user, course.org_id, db)
    await check_resource_access(
        request,
        db,
        user,
        course.course_uuid,
        AccessAction.UPDATE if teacher else AccessAction.READ,
    )
    return course


async def lock_course(db: AsyncSession, course: Course) -> None:
    # Serialize graph writers per course so bootstrap and edge validation see committed edits.
    result = await db.exec(
        select(Course.id).where(Course.id == course.id).with_for_update()
    )
    if result.first() is None:
        raise HTTPException(404, "Course not found")


def _scope(model, course: Course):
    return (model.course_id == course.id, model.org_id == course.org_id)


async def get_course_for_resource(
    db: AsyncSession,
    model: type[KnowledgeNode] | type[KnowledgeEdge],
    resource_uuid: str,
) -> str:
    uuid_column = model.node_uuid if model is KnowledgeNode else model.edge_uuid
    result = await db.exec(
        select(Course.course_uuid)
        .join(model, (model.course_id == Course.id) & (model.org_id == Course.org_id))
        .where(uuid_column == resource_uuid)
    )
    course_uuid = result.first()
    if course_uuid is None:
        raise HTTPException(404, "Knowledge resource not found")
    return course_uuid


async def _curriculum(
    db: AsyncSession, course: Course, *, with_details: bool = False
) -> tuple[dict[int, str], dict[int, dict[int, tuple[str, str, dict | None]]]]:
    chapters = dict(
        (
            await db.exec(
                select(Chapter.id, Chapter.name)
                .join(CourseChapter, CourseChapter.chapter_id == Chapter.id)
                .where(*_scope(CourseChapter, course), *_scope(Chapter, course))
                .order_by(CourseChapter.order, Chapter.id)
            )
        ).all()
    )
    columns = (Activity.details,) if with_details else ()
    rows = (
        await db.exec(
            select(
                ChapterActivity.chapter_id,
                Activity.id,
                Activity.name,
                Activity.activity_uuid,
                *columns,
            )
            .join(Activity, Activity.id == ChapterActivity.activity_id)
            .where(
                *_scope(ChapterActivity, course),
                *_scope(Activity, course),
                ChapterActivity.chapter_id.in_(chapters),
            )
            .order_by(ChapterActivity.order, Activity.id)
        )
    ).all()
    activities = {chapter_id: {} for chapter_id in chapters}
    for chapter_id, activity_id, title, uuid, *details in rows:
        activities[chapter_id][activity_id] = (
            title,
            uuid,
            details[0] if details else None,
        )
    return chapters, activities


async def _nodes(db: AsyncSession, course: Course) -> list[KnowledgeNode]:
    return list(
        (
            await db.exec(
                select(KnowledgeNode)
                .where(*_scope(KnowledgeNode, course))
                .order_by(KnowledgeNode.order_index, KnowledgeNode.id)
            )
        ).all()
    )


async def _edges(db: AsyncSession, course: Course) -> list[KnowledgeEdge]:
    return list(
        (
            await db.exec(
                select(KnowledgeEdge)
                .where(*_scope(KnowledgeEdge, course))
                .order_by(KnowledgeEdge.id)
            )
        ).all()
    )


def _node_read(
    node: KnowledgeNode, chapters: dict, activities: dict, completed: set[int]
) -> KnowledgeNodeRead:
    activity = activities.get(node.chapter_id, {}).get(node.activity_id)
    return KnowledgeNodeRead(
        **node.model_dump(),
        chapter_name=chapters.get(node.chapter_id),
        activity_uuid=activity[1] if activity else None,
        mastery_status=(
            "unlinked"
            if not activity
            else "completed"
            if node.activity_id in completed
            else "incomplete"
        ),
    )


def _edge_read(edge: KnowledgeEdge, node_uuids: dict[int, str]) -> KnowledgeEdgeRead:
    return KnowledgeEdgeRead(
        **edge.model_dump(exclude={"id"}),
        source_node_uuid=node_uuids[edge.source_node_id],
        target_node_uuid=node_uuids[edge.target_node_id],
    )


async def read_graph(
    request: Request,
    db: AsyncSession,
    course: Course,
    user: PublicUser,
    *,
    teacher: bool = False,
) -> KnowledgeGraphRead:
    if teacher:
        chapters, activities = await _curriculum(db, course)
    else:
        curriculum = await get_course_chapters(
            request, course.id, db, user, False, slim=True, course=course
        )
        chapters = {
            c.id: c.name
            for c in curriculum
            if not c.is_locked and c.org_id == course.org_id
        }
        activities = {
            c.id: {
                a.id: (a.name, a.activity_uuid, None)
                for a in c.activities
                if not a.is_locked
                and a.org_id == course.org_id
                and a.course_id == course.id
            }
            for c in curriculum
            if c.id in chapters
        }

    completed = set(
        (
            await db.exec(
                select(TrailStep.activity_id)
                .where(
                    *_scope(TrailStep, course),
                    TrailStep.user_id == user.id,
                    TrailStep.complete.is_(True),
                )
                .distinct()
            )
        ).all()
    )

    nodes = [
        _node_read(node, chapters, activities, completed)
        for node in await _nodes(db, course)
        if teacher
        or (
            (node.chapter_id is None or node.chapter_id in chapters)
            and (
                node.activity_id is None
                or node.activity_id in activities.get(node.chapter_id, {})
            )
        )
    ]
    node_uuids = {node.id: node.node_uuid for node in nodes}
    edges = [
        _edge_read(edge, node_uuids)
        for edge in await _edges(db, course)
        if edge.source_node_id in node_uuids and edge.target_node_id in node_uuids
    ]
    groups = {
        chapter_id: KnowledgeChapterStats(
            chapter_id=chapter_id,
            title=title,
            activities=[
                KnowledgeActivityOption(id=activity_id, title=activity[0])
                for activity_id, activity in activities[chapter_id].items()
            ]
            if teacher
            else [],
        )
        for chapter_id, title in chapters.items()
    }
    for node in nodes:
        group = groups.setdefault(
            node.chapter_id,
            KnowledgeChapterStats(chapter_id=node.chapter_id, title=node.chapter_name),
        )
        group.node_count += 1
        group.completed_count += node.mastery_status == "completed"

    return KnowledgeGraphRead(
        course_uuid=course.course_uuid,
        course_name=course.name,
        nodes=nodes,
        edges=edges,
        chapters=list(groups.values()),
    )


async def _validate_card(
    db: AsyncSession, course: Course, values: dict, *, node: KnowledgeNode | None = None
) -> tuple[dict, dict]:
    chapters, activities = await _curriculum(db, course)
    chapter_id, activity_id = values["chapter_id"], values["activity_id"]
    if chapter_id is not None and chapter_id not in chapters:
        raise HTTPException(422, "Chapter does not belong to this course")
    if activity_id is not None:
        if chapter_id is None:
            chapter_id = next(
                (key for key, items in activities.items() if activity_id in items), None
            )
            values["chapter_id"] = chapter_id
        if activity_id not in activities.get(chapter_id, {}):
            raise HTTPException(422, "Activity does not belong to the selected chapter")
    code = (
        await db.exec(
            select(KnowledgeNode).where(
                *_scope(KnowledgeNode, course), KnowledgeNode.code == values["code"]
            )
        )
    ).first()
    if code is not None and (node is None or code.id != node.id):
        raise HTTPException(409, "Knowledge card code already exists")
    return chapters, activities


async def create_node(
    db: AsyncSession, course: Course, payload: KnowledgeNodeCreate
) -> KnowledgeNodeRead:
    await lock_course(db, course)
    values = payload.model_dump()
    chapters, activities = await _validate_card(db, course, values)
    now = _now()
    node = KnowledgeNode(
        **values,
        node_uuid=str(uuid4()),
        org_id=course.org_id,
        course_id=course.id,
        created_at=now,
        updated_at=now,
    )
    db.add(node)
    await db.flush()
    result = _node_read(node, chapters, activities, set())
    await db.commit()
    return result


async def _find_node(db: AsyncSession, course: Course, node_uuid: str) -> KnowledgeNode:
    node = (
        await db.exec(
            select(KnowledgeNode).where(
                *_scope(KnowledgeNode, course), KnowledgeNode.node_uuid == node_uuid
            )
        )
    ).first()
    if node is None:
        raise HTTPException(404, "Knowledge card not found in this course")
    return node


async def update_node(
    db: AsyncSession, course: Course, node_uuid: str, payload: KnowledgeNodeUpdate
) -> KnowledgeNodeRead:
    await lock_course(db, course)
    node = await _find_node(db, course, node_uuid)
    changes = payload.model_dump(exclude_unset=True)
    current = node.model_dump(include=set(KnowledgeNodeCreate.model_fields))
    values = current | changes
    chapters, activities = await _validate_card(db, course, values, node=node)
    node.sqlmodel_update(values, update={"updated_at": _now()})
    result = _node_read(node, chapters, activities, set())
    await db.commit()
    return result


async def delete_node(db: AsyncSession, course: Course, node_uuid: str) -> None:
    await lock_course(db, course)
    node = await _find_node(db, course, node_uuid)
    await db.execute(
        delete(KnowledgeEdge).where(
            *_scope(KnowledgeEdge, course),
            or_(
                KnowledgeEdge.source_node_id == node.id,
                KnowledgeEdge.target_node_id == node.id,
            ),
        )
    )
    await db.delete(node)
    await db.commit()


def _would_cycle(
    prerequisites: dict[int, set[int]], source_id: int, target_id: int
) -> bool:
    pending = [target_id]
    visited = set()
    while pending:
        next_id = pending.pop()
        if next_id == source_id:
            return True
        if next_id not in visited:
            visited.add(next_id)
            pending.extend(prerequisites.get(next_id, ()))
    return False


def _prerequisites(edges: list[KnowledgeEdge]) -> dict[int, set[int]]:
    outgoing = defaultdict(set)
    for edge in edges:
        if edge.relation_type == "prerequisite":
            outgoing[edge.source_node_id].add(edge.target_node_id)
    return outgoing


def _new_edge(
    course: Course, source: int, target: int, relation: str, now: str
) -> KnowledgeEdge:
    return KnowledgeEdge(
        edge_uuid=str(uuid4()),
        org_id=course.org_id,
        course_id=course.id,
        source_node_id=source,
        target_node_id=target,
        relation_type=relation,
        created_at=now,
    )


async def save_edge(
    db: AsyncSession,
    course: Course,
    payload: KnowledgeEdgeCreate,
    *,
    edge_uuid: str | None = None,
) -> KnowledgeEdgeRead:
    await lock_course(db, course)
    existing = (
        await _find_edge(db, course, edge_uuid) if edge_uuid is not None else None
    )
    source = await _find_node(db, course, payload.source_node_uuid)
    target = await _find_node(db, course, payload.target_node_uuid)
    if source.id == target.id:
        raise HTTPException(422, "A card cannot link to itself")
    relation = payload.relation_type
    edges = [edge for edge in await _edges(db, course) if edge is not existing]
    if relation == "related" and source.id > target.id:
        source, target = target, source
    if any(
        e.source_node_id == source.id
        and e.target_node_id == target.id
        and e.relation_type == relation
        for e in edges
    ):
        raise HTTPException(409, "Knowledge relationship already exists")
    if relation == "prerequisite" and _would_cycle(
        _prerequisites(edges), source.id, target.id
    ):
        raise HTTPException(422, "Prerequisite relationships cannot form a cycle")

    if existing is None:
        edge = _new_edge(course, source.id, target.id, relation, _now())
        db.add(edge)
    else:
        edge = existing
        edge.source_node_id = source.id
        edge.target_node_id = target.id
        edge.relation_type = relation
    result = _edge_read(
        edge, {source.id: source.node_uuid, target.id: target.node_uuid}
    )
    await db.commit()
    return result


async def _find_edge(db: AsyncSession, course: Course, edge_uuid: str) -> KnowledgeEdge:
    edge = (
        await db.exec(
            select(KnowledgeEdge).where(
                *_scope(KnowledgeEdge, course), KnowledgeEdge.edge_uuid == edge_uuid
            )
        )
    ).first()
    if edge is None:
        raise HTTPException(404, "Knowledge relationship not found")
    return edge


async def delete_edge(db: AsyncSession, course: Course, edge_uuid: str) -> None:
    await lock_course(db, course)
    await db.delete(await _find_edge(db, course, edge_uuid))
    await db.commit()


async def bootstrap(db: AsyncSession, course: Course) -> KnowledgeBootstrapRead:
    await lock_course(db, course)
    chapters, activities = await _curriculum(db, course, with_details=True)
    nodes = await _nodes(db, course)
    by_activity = {}
    for node in nodes:
        if node.activity_id is not None:
            by_activity.setdefault(node.activity_id, node)
    codes = {node.code for node in nodes}
    seen_activities = set()
    new_nodes = []
    sequence = []
    number = 1
    skipped = 0
    now = _now()

    for column, (chapter_id, entries) in enumerate(activities.items()):
        for row, (activity_id, (title, _, details)) in enumerate(entries.items()):
            if activity_id in seen_activities:
                continue
            seen_activities.add(activity_id)
            if activity_id in by_activity:
                sequence.append(by_activity[activity_id])
                skipped += 1
                continue
            while f"KP-{number:02d}" in codes:
                number += 1
            description = (
                details.get("description") if isinstance(details, dict) else ""
            )
            node = KnowledgeNode(
                node_uuid=str(uuid4()),
                org_id=course.org_id,
                course_id=course.id,
                chapter_id=chapter_id,
                activity_id=activity_id,
                code=f"KP-{number:02d}",
                title=title.strip()[:160] or f"KP-{number:02d}",
                summary=description[:12000] if isinstance(description, str) else "",
                tags_json={"chapter": [chapters[chapter_id].strip()[:160]]}
                if chapters[chapter_id].strip()
                else {},
                position_x=column * CHAPTER_SPACING,
                position_y=row * NODE_SPACING,
                order_index=len(sequence),
                created_at=now,
                updated_at=now,
            )
            db.add(node)
            new_nodes.append(node)
            sequence.append(node)
            number += 1

    await db.flush()
    new_ids = {node.id for node in new_nodes}
    prerequisites = _prerequisites(await _edges(db, course))
    created_edges = 0
    for source, target in zip(sequence, sequence[1:]):
        if source.id not in new_ids and target.id not in new_ids:
            continue
        if target.id in prerequisites[source.id] or _would_cycle(
            prerequisites, source.id, target.id
        ):
            continue
        db.add(_new_edge(course, source.id, target.id, "prerequisite", now))
        prerequisites[source.id].add(target.id)
        created_edges += 1

    await db.commit()
    return KnowledgeBootstrapRead(
        created_nodes=len(new_nodes),
        created_edges=created_edges,
        skipped_activities=skipped,
    )
