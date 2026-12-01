"""Exercise the independently mountable knowledge router with real course RBAC."""

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.core.events.database import get_db_session
from src.db.courses.activities import Activity
from src.db.courses.chapter_activities import ChapterActivity
from src.db.courses.chapters import Chapter
from src.db.courses.course_chapters import CourseChapter
from src.db.courses.courses import Course
from src.db.ext.knowledge import KnowledgeNode
from src.db.trail_runs import TrailRun
from src.db.trail_steps import TrailStep
from src.db.trails import Trail
from src.routers.ext.knowledge import router
from src.security.api_token_utils import get_authenticated_non_api_token_user


@pytest.fixture
def as_user(db):
    def client(user):
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_db_session] = lambda: db
        app.dependency_overrides[get_authenticated_non_api_token_user] = lambda: user
        return AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test/knowledge/"
        )

    return client


async def add_activity(db, course, chapter, template, number, order, *, published=True):
    activity = Activity(
        name=f"Activity {number}",
        activity_uuid=f"activity_{number}",
        activity_type=template.activity_type,
        activity_sub_type=template.activity_sub_type,
        org_id=course.org_id,
        course_id=course.id,
        published=published,
        details={"description": f"Summary {number}"},
    )
    db.add(activity)
    await db.flush()
    db.add(
        ChapterActivity(
            chapter_id=chapter.id,
            activity_id=activity.id,
            course_id=course.id,
            org_id=course.org_id,
            order=order,
            creation_date="",
            update_date="",
        )
    )
    await db.flush()
    return activity


async def test_bootstrap_and_export_60_cards(
    as_user, admin_user, course, chapter, activity, db
):
    later = Chapter(
        name="Second chapter",
        chapter_uuid="chapter_later",
        course_id=course.id,
        org_id=course.org_id,
    )
    db.add(later)
    await db.flush()
    db.add(
        CourseChapter(
            chapter_id=later.id,
            course_id=course.id,
            org_id=course.org_id,
            order=2,
            creation_date="",
            update_date="",
        )
    )
    for number in range(2, 62):
        await add_activity(
            db, course, chapter if number <= 30 else later, activity, number, number
        )
    await db.commit()

    async with as_user(admin_user) as client:
        course_uuid = course.course_uuid
        first = (await client.post(f"bootstrap/{course_uuid}")).json()
        assert first == {
            "created_nodes": 61,
            "created_edges": 60,
            "skipped_activities": 0,
        }
        second = (await client.post(f"bootstrap/{course_uuid}")).json()
        assert second == {
            "created_nodes": 0,
            "created_edges": 0,
            "skipped_activities": 61,
        }
        body = (await client.get(f"graph/{course_uuid}")).json()
        assert [group["node_count"] for group in body["chapters"]] == [30, 31]
        assert body["nodes"][0]["code"] == "KP-01"
        assert body["nodes"][30]["position_x"] > body["nodes"][0]["position_x"]
        assert body["nodes"][30]["position_y"] == 0
        assert body["edges"][29]["source_node_uuid"] == body["nodes"][29]["node_uuid"]
        assert body["edges"][29]["target_node_uuid"] == body["nodes"][30]["node_uuid"]

        patched = await client.patch(
            f"nodes/{body['nodes'][0]['node_uuid']}",
            json={
                "summary": "<script>alert(1)</script> | literal",
            },
        )
        assert patched.status_code == 200
        md = await client.get(f"export/{course_uuid}")
        assert md.headers["content-type"].startswith("text/markdown")
        assert "课程知识点体系说明文档" in md.text
        assert "共 61 个知识点" in md.text
        assert "KP-01 Test Activity" in md.text
        assert "Second chapter" in md.text and "Summary 61" in md.text
        assert "<script>" not in md.text and "&#124;" in md.text
        html = await client.get(f"export/{course_uuid}?format=html")
        assert html.headers["content-type"].startswith("text/html")
        assert "@page" in html.text and "先修知识点" in html.text
        assert html.text.count("<article>") == 61
        assert "KP-01 Test Activity" in html.text
        assert "&lt;script&gt;" in html.text and "<script>" not in html.text


async def test_node_edge_crud(as_user, admin_user, course, chapter, activity):
    async with as_user(admin_user) as client:
        nodes_url = f"nodes/{course.course_uuid}"
        edges_url = f"edges/{course.course_uuid}"
        first = await client.post(
            nodes_url,
            json={
                "title": "First",
                "code": "A",
                "activity_id": activity.id,
                "tags_json": {
                    "case": ["Case one"],
                    "chapter": ["Intro"],
                    "knowledge": ["Topic"],
                },
            },
        )
        assert first.status_code == 201
        assert first.json()["chapter_id"] == chapter.id
        assert first.json()["tags_json"]["case"] == ["Case one"]
        assert (
            await client.post(nodes_url, json={"title": "Duplicate", "code": "A"})
        ).status_code == 409
        assert (
            await client.post(
                nodes_url,
                json={
                    "title": "Invalid",
                    "code": "Z",
                    "chapter_id": 999,
                },
            )
        ).status_code == 422
        second = await client.post(nodes_url, json={"title": "Second", "code": "B"})
        source, target = (response.json()["node_uuid"] for response in (first, second))
        update = await client.patch(
            f"nodes/{source}",
            json={
                "difficulty": "advanced",
                "mastery_level": "analyze",
                "activity_id": None,
            },
        )
        assert update.json()["difficulty"] == "advanced"
        assert (
            update.json()["activity_id"] is None and update.json()["title"] == "First"
        )
        assert (
            await client.patch(f"nodes/{source}", json={"title": None})
        ).status_code == 422

        def edge(a, b, kind="prerequisite"):
            return {"source_node_uuid": a, "target_node_uuid": b, "relation_type": kind}

        assert (
            await client.post(edges_url, json=edge(source, source))
        ).status_code == 422
        created = await client.post(edges_url, json=edge(source, target))
        assert created.status_code == 201
        assert (
            await client.post(edges_url, json=edge(source, target))
        ).status_code == 409
        assert (
            await client.post(edges_url, json=edge(target, source))
        ).status_code == 422
        related = await client.post(edges_url, json=edge(target, source, "related"))
        assert related.status_code == 201
        assert (
            await client.post(edges_url, json=edge(source, target, "related"))
        ).status_code == 409
        edge_uuid = related.json()["edge_uuid"]
        edited = await client.patch(
            f"edges/{edge_uuid}", json=edge(target, source, "extends")
        )
        assert edited.status_code == 200 and edited.json()["relation_type"] == "extends"
        assert edited.json()["edge_uuid"] == edge_uuid
        assert (await client.delete(f"edges/{edge_uuid}")).status_code == 204
        assert (await client.delete(f"nodes/{target}")).status_code == 204
        body = (await client.get(f"graph/{course.course_uuid}")).json()
        assert [card["node_uuid"] for card in body["nodes"]] == [source]
        assert not body["edges"]


async def test_student_sees_own_completion_and_published_cards(
    as_user, admin_user, regular_user, db, course, chapter, activity
):
    draft = await add_activity(db, course, chapter, activity, 2, 2, published=False)
    other = await add_activity(db, course, chapter, activity, 3, 3)
    locked = await add_activity(db, course, chapter, activity, 4, 4)
    locked.lock_type = "restricted"
    db.add(locked)
    for user, completed_activity in [(regular_user, activity), (admin_user, other)]:
        scope = {
            "org_id": course.org_id,
            "user_id": user.id,
            "creation_date": "",
            "update_date": "",
        }
        trail = Trail(**scope)
        db.add(trail)
        await db.flush()
        run = TrailRun(**scope, trail_id=trail.id, course_id=course.id)
        db.add(run)
        await db.flush()
        db.add(
            TrailStep(
                **scope,
                trail_id=trail.id,
                trailrun_id=run.id,
                course_id=course.id,
                activity_id=completed_activity.id,
                complete=True,
                teacher_verified=False,
                grade="",
            )
        )
    await db.commit()

    async with as_user(admin_user) as client:
        assert (await client.post(f"bootstrap/{course.course_uuid}")).status_code == 200
        teacher = (
            await client.get(f"graph/{course.course_uuid}?teacher_view=true")
        ).json()
        assert draft.id in [node["activity_id"] for node in teacher["nodes"]]

    async with as_user(regular_user) as client:
        response = await client.get(f"graph/{course.course_uuid}")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, no-store"
        body = response.json()
        assert {
            node["activity_id"]: node["mastery_status"] for node in body["nodes"]
        } == {
            activity.id: "completed",
            other.id: "incomplete",
        }
        assert body["chapters"][0]["completed_count"] == 1
        assert not body["edges"]
        assert (
            await client.get(f"graph/{course.course_uuid}?teacher_view=true")
        ).status_code == 403


async def test_regular_user_and_cross_org_cannot_manage(
    as_user, admin_user, regular_user, db, course, other_org, activity
):
    uuid = course.course_uuid
    async with as_user(admin_user) as client:
        card = (
            await client.post(f"nodes/{uuid}", json={"title": "Existing", "code": "A"})
        ).json()
    async with as_user(regular_user) as client:
        assert (
            await client.post(f"nodes/{uuid}", json={"title": "New", "code": "B"})
        ).status_code == 403
        assert (
            await client.patch(f"nodes/{card['node_uuid']}", json={"title": "New"})
        ).status_code == 403
        assert (await client.delete(f"nodes/{card['node_uuid']}")).status_code == 403
        assert (await client.post(f"bootstrap/{uuid}")).status_code == 403
        assert (await client.get(f"export/{uuid}")).status_code == 403

    foreign = Course(
        name="Private course",
        org_id=other_org.id,
        course_uuid="course_foreign",
        public=False,
        published=True,
        open_to_contributors=False,
    )
    db.add(foreign)
    await db.flush()
    db.add(
        KnowledgeNode(
            node_uuid="foreign-node",
            code="F",
            title="Foreign card",
            org_id=other_org.id,
            course_id=foreign.id,
            created_at="",
            updated_at="",
        )
    )
    await db.commit()
    async with as_user(admin_user) as client:
        assert (
            await client.post(f"bootstrap/{foreign.course_uuid}")
        ).status_code == 403
        assert (await client.get(f"graph/{foreign.course_uuid}")).status_code == 403
        assert (
            await client.patch("nodes/foreign-node", json={"title": "Changed"})
        ).status_code == 403
        assert (await client.delete("nodes/foreign-node")).status_code == 403
        response = await client.post(
            f"edges/{uuid}",
            json={
                "source_node_uuid": card["node_uuid"],
                "target_node_uuid": "foreign-node",
            },
        )
        assert response.status_code == 404
