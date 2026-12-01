"""HTTP tests for the standalone cases router using the shared SQLite fixtures."""

import pytest
from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient

from src.core.events.database import get_db_session
from src.db.courses.courses import Course
from src.db.ext.cases import CourseCase
from src.routers.ext.cases import router
from src.security.api_token_utils import get_authenticated_non_api_token_user


@pytest.fixture
async def client(db, admin_user, regular_user):
    app = FastAPI()
    app.include_router(router, prefix="/ext/cases")

    async def current_user(request: Request):
        return regular_user if request.headers.get("x-test-student") else admin_user

    app.dependency_overrides[get_db_session] = lambda: db
    app.dependency_overrides[get_authenticated_non_api_token_user] = current_user
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test/ext/cases/"
    ) as http:
        yield http


STUDENT = {"x-test-student": "1"}


async def create(client, course, **fields):
    response = await client.post(
        f"create/{course.course_uuid}", json={"title": "Draft case", **fields}
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.asyncio
async def test_create_update_delete_and_draft_visibility(client, course, chapter):
    draft = await create(
        client,
        course,
        chapter_id=chapter.id,
        dataset_url="https://example.org/data",
        tags_json=["AI"],
    )
    assert draft["org_id"] == course.org_id
    assert draft["course_id"] == course.id
    assert draft["chapter_id"] == chapter.id
    assert draft["published"] is False

    path = f"list/{course.course_uuid}"
    assert (await client.get(path)).json() == []
    assert (await client.get(path, params={"include_drafts": True})).json() == [draft]
    for params in ({}, {"include_drafts": True}):
        response = await client.get(path, headers=STUDENT, params=params)
        assert response.status_code == 200
        assert response.json() == []

    edited = await client.patch(
        draft["case_uuid"],
        json={
            "title": "Published case",
            "published": True,
            "dataset_url": None,
            "chapter_id": None,
        },
    )
    assert edited.status_code == 200, edited.text
    published = edited.json()
    assert published["title"] == "Published case"
    assert published["dataset_url"] is None
    assert published["chapter_id"] is None
    assert published["tags_json"] == ["AI"]
    assert published["created_at"] == draft["created_at"]
    assert published["updated_at"] != draft["updated_at"]
    assert (await client.get(path, headers=STUDENT)).json() == [published]

    assert (await client.delete(draft["case_uuid"])).status_code == 204
    assert (await client.get(path, params={"include_drafts": True})).json() == []
    assert (
        await client.patch(draft["case_uuid"], json={"title": "Gone"})
    ).status_code == 404


@pytest.mark.asyncio
async def test_filters_and_order(client, course):
    later = await create(
        client,
        course,
        title="Wafer inspection",
        industry="semiconductor",
        difficulty="advanced",
        summary="Review image defects",
        order_index=20,
        published=True,
    )
    first = await create(
        client,
        course,
        title="Wafer process",
        industry="semiconductor",
        difficulty="basic",
        problem_statement="A 10% pressure increase",
        order_index=2,
        published=True,
    )
    additive = await create(
        client,
        course,
        title="Equipment maintenance",
        industry="additive",
        difficulty="basic",
        order_index=5,
        published=True,
    )

    for params, expected in [
        ({}, [first, additive, later]),
        ({"industry": "semiconductor"}, [first, later]),
        ({"difficulty": "basic"}, [first, additive]),
        (
            {"keyword": "WAFER", "difficulty": "advanced", "industry": "semiconductor"},
            [later],
        ),
        ({"keyword": "image DEFECTS"}, [later]),
        ({"keyword": "10%"}, [first]),
        ({"keyword": "%"}, [first]),
    ]:
        response = await client.get(
            f"list/{course.course_uuid}", params=params, headers=STUDENT
        )
        assert response.status_code == 200, response.text
        assert response.json() == expected


@pytest.mark.asyncio
async def test_seed_adds_three_drafts_and_preserves_edits(client, course):
    path = f"seed-samples/{course.course_uuid}"
    response = await client.post(path)
    assert response.status_code == 200, response.text
    drafts = response.json()
    assert {draft["title"] for draft in drafts} == {
        "半导体工艺异常检测",
        "增材制造设备预测性维护",
        "新能源电池质量检测",
    }
    assert all(
        not draft["published"] and draft["problem_statement"] for draft in drafts
    )
    case_uuid = drafts[0]["case_uuid"]
    assert (
        await client.patch(case_uuid, json={"title": "课堂案例", "published": True})
    ).status_code == 200
    assert (await client.post(path)).json() == []
    visible = (await client.get(f"list/{course.course_uuid}", headers=STUDENT)).json()
    assert [case["title"] for case in visible] == ["课堂案例"]
    assert (await client.delete(drafts[1]["case_uuid"])).status_code == 204
    assert [draft["case_uuid"] for draft in (await client.post(path)).json()] == [
        drafts[1]["case_uuid"]
    ]


@pytest.mark.asyncio
async def test_regular_user_cannot_write(client, course):
    case = await create(client, course)
    for method, path in (
        ("POST", f"create/{course.course_uuid}"),
        ("PATCH", case["case_uuid"]),
        ("DELETE", case["case_uuid"]),
        ("POST", f"seed-samples/{course.course_uuid}"),
    ):
        response = await client.request(
            method, path, headers=STUDENT, json={"title": "Forbidden"}
        )
        assert response.status_code == 403, response.text


@pytest.mark.asyncio
async def test_listing_requires_course_read_access(client, db, course):
    await create(client, course, published=True)
    course.public = False
    course.published = False
    await db.commit()

    response = await client.get(f"list/{course.course_uuid}", headers=STUDENT)
    assert response.status_code == 403, response.text


@pytest.mark.asyncio
async def test_cross_org_access_denied(client, db, other_org):
    foreign_course = Course(
        name="Other organization course",
        description="",
        org_id=other_org.id,
        course_uuid="course_foreign",
        public=True,
        published=True,
        open_to_contributors=False,
    )
    db.add(foreign_course)
    await db.flush()
    foreign_case = CourseCase(
        case_uuid="case_foreign",
        title="Other case",
        org_id=other_org.id,
        course_id=foreign_course.id,
        published=True,
        created_at="",
        updated_at="",
    )
    db.add(foreign_case)
    await db.commit()

    for method, path in (
        ("GET", "list/course_foreign"),
        ("POST", "create/course_foreign"),
        ("POST", "seed-samples/course_foreign"),
        ("PATCH", "case_foreign"),
        ("DELETE", "case_foreign"),
    ):
        response = await client.request(method, path, json={"title": "Forbidden"})
        assert response.status_code == 403, response.text


@pytest.mark.asyncio
async def test_rejects_invalid_edits_and_resource_links(client, course):
    path = f"create/{course.course_uuid}"
    for fields in (
        {"title": "   "},
        {"chapter_id": 999},
        {"difficulty": "expert"},
        {"demo_url": "javascript:alert(1)"},
        {"demo_url": "https://user:secret@example.org"},
        {"order_index": 2147483648},
    ):
        response = await client.post(path, json={"title": "Test", **fields})
        assert response.status_code == 422, response.text

    case = await create(client, course)
    for fields in ({"title": None}, {"published": None}, {"tags_json": None}):
        response = await client.patch(case["case_uuid"], json=fields)
        assert response.status_code == 422, response.text
