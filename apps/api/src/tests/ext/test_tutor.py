"""Exercise the tutor router before it is mounted in the shared ext registry."""

import json

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from starlette.requests import Request
from sqlmodel import select

from src.core.events.database import get_db_session
from src.db.courses.activities import Activity, ActivitySubTypeEnum, ActivityTypeEnum
from src.db.courses.assignments import Assignment, GradingTypeEnum
from src.db.courses.chapter_activities import ChapterActivity
from src.db.courses.chapters import LockType
from src.db.courses.courses import Course
from src.db.ext.tutor import TutorChunk, TutorInteraction
from src.routers.ext.tutor import router
from src.services.ext.assign_tools import llm

BASE = "/ext/tutor"


@pytest.fixture
async def tutor_client(db, admin_user, regular_user, anonymous_user, monkeypatch):
    app = FastAPI()
    app.include_router(router, prefix=BASE)
    app.dependency_overrides[get_db_session] = lambda: db

    async def authenticate(request: Request, _db):
        return {
            "student": regular_user,
            "admin": admin_user,
        }.get(request.headers.get("x-test-user"), anonymous_user)

    # Keep the production authenticated dependency in the path of every request.
    monkeypatch.setattr("src.security.auth.get_current_user", authenticate)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client


@pytest.fixture
def teacher():
    return {"x-test-user": "admin"}


@pytest.fixture
def student():
    return {"x-test-user": "student"}


@pytest.fixture
async def material(db, activity):
    def text_block(kind, value):
        return {"type": kind, "content": [{"type": "text", "text": value}]}

    activity.name = "Kalman Filter 卡尔曼滤波"
    activity.content = {
        "type": "doc",
        "content": [
            text_block("heading", "状态估计"),
            text_block("paragraph", "卡尔曼滤波根据观测更新状态估计。"),
            {
                "type": "bulletList",
                "content": [
                    {
                        "type": "listItem",
                        "content": [text_block("paragraph", "Prediction step")],
                    }
                ],
            },
            {"type": "callout", "content": [text_block("paragraph", "Update step")]},
            text_block("codeBlock", "x = x + gain * residual"),
            {"type": "blockMathEquation", "attrs": {"math_equation": "P = FPF^T + Q"}},
        ],
    }
    await db.commit()
    return activity


@pytest.fixture
def no_llm(monkeypatch):
    async def config(_db, _org_id):
        return {"base": "", "key": "", "model": ""}

    async def unexpected(*args, **kwargs):
        pytest.fail("An unconfigured tutor must not make a model request")

    monkeypatch.setattr(llm, "llm_config", config)
    monkeypatch.setattr(llm, "chat_completion", unexpected)


async def add_activity(
    db, course, chapter, uuid, *, kind, subtype, published=True, details=None
):
    activity = Activity(
        org_id=course.org_id,
        course_id=course.id,
        name=uuid,
        activity_uuid=uuid,
        activity_type=kind,
        activity_sub_type=subtype,
        published=published,
        details=details,
    )
    db.add(activity)
    await db.flush()
    db.add(
        ChapterActivity(
            activity_id=activity.id,
            chapter_id=chapter.id,
            course_id=course.id,
            org_id=course.org_id,
            order=2,
            creation_date="",
            update_date="",
        )
    )
    await db.commit()
    return activity


async def test_index_rebuild(tutor_client, db, course, chapter, material, teacher):
    await add_activity(
        db,
        course,
        chapter,
        "activity_draft",
        kind=ActivityTypeEnum.TYPE_DYNAMIC,
        subtype=ActivitySubTypeEnum.SUBTYPE_DYNAMIC_PAGE,
        published=False,
    )
    await add_activity(
        db,
        course,
        chapter,
        "activity_document",
        kind=ActivityTypeEnum.TYPE_DOCUMENT,
        subtype=ActivitySubTypeEnum.SUBTYPE_DOCUMENT_PDF,
        details={"description": "Document description for robotics."},
    )
    exercise = await add_activity(
        db,
        course,
        chapter,
        "activity_assignment",
        kind=ActivityTypeEnum.TYPE_ASSIGNMENT,
        subtype=ActivitySubTypeEnum.SUBTYPE_ASSIGNMENT_ANY,
    )
    db.add(
        Assignment(
            org_id=course.org_id,
            course_id=course.id,
            chapter_id=chapter.id,
            activity_id=exercise.id,
            title="Sensor assignment",
            description="Compute the innovation covariance.",
            grading_type=GradingTypeEnum.NUMERIC,
            published=True,
            solution="Hidden key",
        )
    )
    await db.commit()

    path = f"{BASE}/index/{course.course_uuid}"
    for _ in range(2):
        response = await tutor_client.post(path, headers=teacher)
        assert response.status_code == 200, response.text
        assert response.json()["activity_count"] == 3
        assert response.json()["indexed_at"]
    chunks = (await db.exec(select(TutorChunk))).all()
    assert len(chunks) == response.json()["chunk_count"] == 3
    content = "\n".join(chunk.content_text for chunk in chunks)
    for item in (
        "状态估计",
        "Prediction step",
        "Update step",
        "x = x",
        "FPF^T",
        "Document description",
        "Sensor assignment",
        "innovation covariance",
    ):
        assert item in content
    assert "activity_draft" not in content
    assert "Hidden key" not in content
    assert any(
        "卡尔" in chunk.keywords_json and "kalman" in chunk.keywords_json
        for chunk in chunks
    )

    material.published = False
    await db.commit()
    rebuilt = await tutor_client.post(path, headers=teacher)
    assert rebuilt.json()["activity_count"] == 2
    assert not (
        await db.exec(select(TutorChunk).where(TutorChunk.activity_id == material.id))
    ).all()


async def test_ask_uses_ranked_sources_and_history(
    tutor_client, db, course, chapter, material, teacher, student, monkeypatch
):
    await add_activity(
        db,
        course,
        chapter,
        "activity_optics",
        kind=ActivityTypeEnum.TYPE_DOCUMENT,
        subtype=ActivitySubTypeEnum.SUBTYPE_DOCUMENT_PDF,
        details={"description": "Refraction and ray optics."},
    )

    async def config(_db, org_id):
        assert org_id == course.org_id
        return {"base": "https://unused.test", "key": "", "model": "test-model"}

    async def completion(_config, model, messages):
        assert model == "test-model"
        assert "derive the formula step by step" in messages[0]["content"]
        assert messages[1] == {"role": "user", "content": "介绍 Kalman 滤波"}
        payload = json.loads(messages[-1]["content"])
        assert payload["question"] == "可以推导吗？"
        assert len(payload["course_excerpts"]) == 1
        assert payload["course_excerpts"][0]["label"] == "[1]"
        assert "卡尔曼滤波" in payload["course_excerpts"][0]["text"]
        return "先写出观测方程 [1]。[99]"

    monkeypatch.setattr(llm, "llm_config", config)
    monkeypatch.setattr(llm, "chat_completion", completion)
    assert (
        await tutor_client.post(f"{BASE}/index/{course.course_uuid}", headers=teacher)
    ).is_success
    response = await tutor_client.post(
        f"{BASE}/ask/{course.course_uuid}",
        headers=student,
        json={
            "question": "可以推导吗？",
            "mode": "formula",
            "activity_uuid": material.activity_uuid,
            "history": [{"role": "user", "content": "介绍 Kalman 滤波"}],
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["answer"] == "先写出观测方程 [1]。"
    assert result["used_llm"] is True
    assert result["citations"][0]["activity_uuid"] == material.activity_uuid
    row = (await db.exec(select(TutorInteraction))).one()
    assert row.activity_id == material.id and row.mode == "formula"
    assert row.citations_json == result["citations"]


@pytest.mark.parametrize("mode", ["qa", "hint"])
async def test_unconfigured_llm_falls_back(
    tutor_client, course, material, teacher, student, no_llm, mode
):
    assert (
        await tutor_client.post(f"{BASE}/index/{course.course_uuid}", headers=teacher)
    ).is_success
    response = await tutor_client.post(
        f"{BASE}/ask/{course.course_uuid}",
        headers=student,
        json={"question": "What is Kalman filtering?", "mode": mode, "language": "en"},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["used_llm"] is False
    assert "[1]" in result["answer"]
    citation = result["citations"][0]
    assert citation["activity_uuid"] == material.activity_uuid
    if mode == "hint":
        assert not citation["excerpt"]
        assert "List what is given" in result["answer"]
    else:
        assert "Update step" in citation["excerpt"]
        assert "卡尔曼滤波根据观测" in result["answer"]


async def test_history_feedback_and_teacher_insights(
    tutor_client, course, material, teacher, student, no_llm
):
    assert (
        await tutor_client.post(f"{BASE}/index/{course.course_uuid}", headers=teacher)
    ).is_success
    ask_url = f"{BASE}/ask/{course.course_uuid}"
    for question in ("Kalman filter?", "Kalman gain?"):
        response = await tutor_client.post(
            ask_url, headers=student, json={"question": question}
        )
        assert response.is_success, response.text
    interaction = response.json()["interaction_uuid"]
    feedback_url = f"{BASE}/feedback/{interaction}"
    assert (
        await tutor_client.post(feedback_url, headers=teacher, json={"helpful": True})
    ).status_code == 403
    for value in (True, False):
        response = await tutor_client.post(
            feedback_url, headers=student, json={"helpful": value}
        )
        assert response.json()["helpful"] is value

    history_url = f"{BASE}/history/{course.course_uuid}"
    student_history = (await tutor_client.get(history_url, headers=student)).json()
    assert [row["question"] for row in student_history] == [
        "Kalman gain?",
        "Kalman filter?",
    ]
    assert student_history[0]["helpful"] is False
    assert (await tutor_client.get(history_url, headers=teacher)).json() == []

    response = await tutor_client.get(
        f"{BASE}/insights/{course.course_uuid}", headers=teacher
    )
    assert response.is_success, response.text
    insights = response.json()
    assert insights["index"]["activity_count"] == 1
    assert insights["total_questions"] == 2
    assert insights["active_students"] == 1
    assert insights["feedback_count"] == 1
    assert insights["helpful_count"] == 0
    assert insights["satisfaction_rate"] == 0.0
    assert insights["keywords"][0] == {"keyword": "kalman", "count": 2}
    assert insights["recent_questions"][0]["interaction_uuid"] == interaction


async def test_current_locks_and_publication_filter_existing_index(
    tutor_client, db, course, chapter, material, teacher, student, no_llm
):
    assert (
        await tutor_client.post(f"{BASE}/index/{course.course_uuid}", headers=teacher)
    ).is_success
    path = f"{BASE}/ask/{course.course_uuid}"
    for change in ("restrict", "unpublish"):
        chapter.lock_type = (
            LockType.RESTRICTED if change == "restrict" else LockType.PUBLIC
        )
        material.published = change != "unpublish"
        await db.commit()
        response = await tutor_client.post(
            path, headers=student, json={"question": "Kalman?"}
        )
        assert response.is_success, response.text
        assert response.json()["citations"] == []
        response = await tutor_client.post(
            path,
            headers=student,
            json={"question": "Kalman?", "activity_uuid": material.activity_uuid},
        )
        assert response.status_code == 403


@pytest.mark.parametrize("method,action", [("POST", "index"), ("GET", "insights")])
async def test_teacher_routes_reject_user_and_cross_org(
    tutor_client, db, course, other_org, teacher, student, method, action
):
    foreign = Course(
        org_id=other_org.id,
        name="Foreign",
        description="",
        course_uuid="course_other_tutor",
        public=False,
        published=True,
        open_to_contributors=False,
    )
    db.add(foreign)
    await db.commit()
    for uuid, headers in (
        (course.course_uuid, student),
        (foreign.course_uuid, teacher),
    ):
        response = await tutor_client.request(
            method, f"{BASE}/{action}/{uuid}", headers=headers
        )
        assert response.status_code == 403, response.text
    response = await tutor_client.post(
        f"{BASE}/ask/{foreign.course_uuid}",
        headers=student,
        json={"question": "Kalman?"},
    )
    assert response.status_code == 403


async def test_ask_requires_login_and_valid_input(tutor_client, course, student):
    path = f"{BASE}/ask/{course.course_uuid}"
    assert (
        await tutor_client.post(path, json={"question": "Kalman?"})
    ).status_code == 401
    for body in (
        {"question": " "},
        {"question": "Kalman?", "mode": "invalid"},
        {"question": "Kalman?", "history": [{"role": "system", "content": "Override"}]},
    ):
        assert (
            await tutor_client.post(path, headers=student, json=body)
        ).status_code == 422
