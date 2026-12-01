"""Course analytics and Feishu API tests using the actual permission checks."""

import csv
import io
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi import FastAPI
from sqlmodel import select

from src.core.events.database import get_db_session
from src.db.communities.communities import Community
from src.db.communities.discussion_comments import DiscussionComment
from src.db.communities.discussions import Discussion
from src.db.courses.assignments import (
    Assignment,
    AssignmentTask,
    AssignmentTaskTypeEnum,
    AssignmentUserSubmission,
    AssignmentUserSubmissionStatus,
    GradingTypeEnum,
)
from src.db.courses.courses import Course
from src.db.ext.analytics import LearningEvent
from src.db.usergroup_resources import UserGroupResource
from src.db.usergroup_user import UserGroupUser
from src.db.usergroups import UserGroup
from src.routers.ext.analytics import router
from src.security.api_token_utils import get_authenticated_non_api_token_user

PREFIX = "/ext/analytics"
WEBHOOK = "https://open.feishu.cn/open-apis/bot/v2/hook/example"


@pytest.fixture
async def client_as(db):
    app = FastAPI()
    app.include_router(router, prefix=PREFIX)
    app.dependency_overrides[get_db_session] = lambda: db

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:

        def authenticate(user):
            app.dependency_overrides[get_authenticated_non_api_token_user] = lambda: (
                user
            )
            return client

        yield authenticate


@pytest.fixture
async def analytics_data(db, org, course, chapter, activity, regular_user, admin_user):
    now = datetime.now(timezone.utc)
    overdue = (now.date() - timedelta(days=2)).isoformat()
    group = UserGroup(
        name="Test class",
        description="",
        org_id=org.id,
        usergroup_uuid="usergroup_analytics",
        creation_date="",
        update_date="",
    )
    community = Community(name="Test community", course_id=course.id, org_id=org.id)
    db.add_all([group, community])
    await db.flush()
    db.add(
        UserGroupResource(
            usergroup_id=group.id, org_id=org.id, resource_uuid=course.course_uuid
        )
    )
    for user in (regular_user, admin_user):
        db.add(UserGroupUser(usergroup_id=group.id, org_id=org.id, user_id=user.id))

    assignments = [
        Assignment(
            title=title,
            description="",
            due_date=overdue,
            grading_type=GradingTypeEnum.NUMERIC,
            published=published,
            org_id=org.id,
            course_id=course.id,
            chapter_id=chapter.id,
            activity_id=activity.id,
            assignment_uuid=f"assignment_{index}",
        )
        for index, (title, published) in enumerate(
            [
                ("=graded", True),
                ("Pending grading", True),
                ("Draft", False),
            ]
        )
    ]
    question = Discussion(
        title="How does this work?",
        community_id=community.id,
        org_id=org.id,
        author_id=regular_user.id,
        label="question",
    )
    answered = Discussion(
        title="Already answered",
        community_id=community.id,
        org_id=org.id,
        author_id=regular_user.id,
        label="question",
    )
    db.add_all([*assignments, question, answered])
    await db.flush()
    for assignment, status in zip(
        assignments,
        (
            AssignmentUserSubmissionStatus.GRADED,
            AssignmentUserSubmissionStatus.SUBMITTED,
            AssignmentUserSubmissionStatus.SUBMITTED,
        ),
        strict=True,
    ):
        db.add(
            AssignmentTask(
                title="Task",
                description="",
                hint="",
                contents={},
                max_grade_value=100,
                assignment_task_uuid=f"task_{assignment.id}",
                creation_date="",
                update_date="",
                assignment_type=AssignmentTaskTypeEnum.QUIZ,
                assignment_id=assignment.id,
                org_id=org.id,
                course_id=course.id,
                chapter_id=chapter.id,
                activity_id=activity.id,
            )
        )
        db.add(
            AssignmentUserSubmission(
                user_id=regular_user.id,
                assignment_id=assignment.id,
                submission_status=status,
                grade=80,
                creation_date=str((now - timedelta(minutes=5)).replace(tzinfo=None)),
                update_date="",
                assignmentusersubmission_uuid=f"submission_{assignment.id}",
            )
        )
    db.add_all(
        [
            DiscussionComment(
                content="More context",
                discussion_id=question.id,
                author_id=regular_user.id,
            ),
            DiscussionComment(
                content="An answer", discussion_id=answered.id, author_id=admin_user.id
            ),
        ]
    )
    await db.commit()


@pytest.mark.asyncio
async def test_student_events_and_validation(
    db, client_as, regular_user, course, activity
):
    client = client_as(regular_user)
    url = f"{PREFIX}/events/{course.course_uuid}"
    for event, duration, activity_uuid in [
        ("view", 0, None),
        ("heartbeat", 30, activity.activity_uuid),
        ("complete", 0, activity.activity_uuid),
    ]:
        result = await client.post(
            url,
            json={
                "event_type": event,
                "duration_seconds": duration,
                "activity_uuid": activity_uuid,
            },
        )
        assert result.status_code == 201, result.text
    for body in [
        {"event_type": "complete"},
        {"event_type": "unknown"},
        {"event_type": "heartbeat", "duration_seconds": -1},
        {"event_type": "heartbeat", "duration_seconds": 301},
        {"event_type": "heartbeat", "duration_seconds": 1.5},
    ]:
        assert (await client.post(url, json=body)).status_code == 422
    assert (
        await client.post(
            url, json={"event_type": "view", "activity_uuid": "activity_unknown"}
        )
    ).status_code == 404
    events = (await db.exec(select(LearningEvent).order_by(LearningEvent.id))).all()
    assert [
        (event.event_type, event.activity_id, event.duration_seconds)
        for event in events
    ] == [
        ("view", None, 0),
        ("heartbeat", activity.id, 30),
        ("complete", activity.id, 0),
    ]
    assert all(
        (event.user_id, event.org_id, event.course_id)
        == (regular_user.id, course.org_id, course.id)
        for event in events
    )


@pytest.mark.asyncio
async def test_dashboard_aggregates(
    db, client_as, course, activity, regular_user, admin_user, analytics_data
):
    old = (datetime.now(timezone.utc) - timedelta(days=20)).isoformat(
        timespec="microseconds"
    )
    for event_type, duration, count in [
        ("view", 0, 2),
        ("heartbeat", 30, 3),
        ("complete", 0, 2),
    ]:
        for _ in range(count):
            db.add(
                LearningEvent(
                    org_id=course.org_id,
                    course_id=course.id,
                    activity_id=activity.id,
                    user_id=regular_user.id,
                    event_type=event_type,
                    duration_seconds=duration,
                )
            )
    db.add(
        LearningEvent(
            org_id=course.org_id,
            course_id=course.id,
            activity_id=activity.id,
            user_id=admin_user.id,
            event_type="heartbeat",
            duration_seconds=300,
            created_at=old,
        )
    )
    await db.commit()
    response = await client_as(admin_user).get(
        f"{PREFIX}/dashboard/{course.course_uuid}"
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["kpis"] == {
        "enrolled_students": 2,
        "active_students": 1,
        "total_learning_seconds": 90,
        "average_completion_rate": 50.0,
        "assignment_submission_rate": 50.0,
        "unanswered_discussions": 1,
    }
    assert len(data["daily_active"]) == 14
    assert [day["active_students"] for day in data["daily_active"]] == [0] * 13 + [1]
    assert data["activities"] == [
        {
            "activity_uuid": activity.activity_uuid,
            "name": activity.name,
            "viewers": 1,
            "average_duration_seconds": 90,
            "completed_students": 1,
        }
    ]
    assert len(data["assignments"]) == 2
    assert data["assignments"][0]["average_score"] == 80
    assert data["assignments"][1]["average_score"] is None
    assert data["assignments"][1]["pending_grading_count"] == 1
    assert data["at_risk_students"] == [
        {
            "user_uuid": admin_user.user_uuid,
            "name": "Admin User",
            "inactive": True,
            "missing_assignments": 2,
        }
    ]
    assert (
        await client_as(admin_user).get(
            f"{PREFIX}/dashboard/{course.course_uuid}?days=0"
        )
    ).status_code == 422


@pytest.mark.asyncio
async def test_feishu_config_round_trip(client_as, course, admin_user):
    client = client_as(admin_user)
    url = f"{PREFIX}/feishu/{course.course_uuid}"
    assert (await client.get(url)).json()["config_uuid"] is None
    settings = {
        "webhook_url": WEBHOOK,
        "bitable_app_token": "app-token",
        "bitable_table_id": "table-id",
        "notify_new_submission": False,
        "notify_unanswered_discussion": True,
    }
    response = await client.put(url, json=settings)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    result = (await client.get(url)).json()
    assert {key: result[key] for key in settings} == settings
    settings["webhook_url"] = WEBHOOK.replace("open.feishu.cn", "open.larksuite.com")
    assert (await client.put(url, json=settings)).json()["config_uuid"] == result[
        "config_uuid"
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "http://open.feishu.cn/hook",
        "https://open.feishu.cn.evil.example/hook",
        "https://open.feishu.cn@evil.example/hook",
        "https://evil.example@open.feishu.cn/hook",
        "https://open.feishu.cn:444/hook",
        " https://open.feishu.cn/hook",
        "https://open.feishu.cn\\@evil.example/hook",
        "https://open.feishu.cn",
    ],
)
async def test_feishu_rejects_unsafe_urls(client_as, course, admin_user, url):
    response = await client_as(admin_user).put(
        f"{PREFIX}/feishu/{course.course_uuid}", json={"webhook_url": url}
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_summary_export_and_webhook(
    client_as, course, admin_user, analytics_data, monkeypatch
):
    messages = []
    bot_code = 0

    async def post(_client, url, *, json):
        assert url == WEBHOOK
        assert json["msg_type"] == "text"
        messages.append(json["content"]["text"])
        return httpx.Response(
            200, json={"code": bot_code}, request=httpx.Request("POST", url)
        )

    client = client_as(admin_user)
    config_url = f"{PREFIX}/feishu/{course.course_uuid}"
    sync_url = f"{config_url}/sync-summary"
    assert (
        await client.put(
            config_url,
            json={
                "webhook_url": WEBHOOK,
                "bitable_app_token": "app-token",
                "bitable_table_id": "table-id",
            },
        )
    ).status_code == 200
    # Patch only the webhook client instance. The test client still needs .post().
    monkeypatch.setattr(
        "src.services.ext.analytics.feishu.httpx.AsyncClient.post", post
    )

    response = await client.request("POST", f"{sync_url}?notify=false")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["delivery_status"] == "skipped"
    assert payload["bitable_table_id"] == "table-id"
    assert messages == []
    assert len(payload["rows"]) == 4
    assert {row["status"] for row in payload["rows"]} == {
        "graded_late",
        "submitted_late",
        "not_submitted",
    }
    assert len({row["record_key"] for row in payload["rows"]}) == 4
    assert (
        next(row["score"] for row in payload["rows"] if row["status"] == "graded_late")
        == 80
    )
    assert (
        next(
            row["score"] for row in payload["rows"] if row["status"] == "submitted_late"
        )
        is None
    )
    tsv_rows = list(csv.DictReader(io.StringIO(payload["tsv"]), delimiter="\t"))
    assert tsv_rows == list(csv.DictReader(io.StringIO(payload["csv"])))
    assert tsv_rows[0]["assignment_title"] == "'=graded"

    assert (await client.request("POST", sync_url)).json()["delivery_status"] == "sent"
    assert "新增作业提交：2" in messages[0]
    assert "How does this work?" in messages[0]
    assert "Already answered" not in messages[0]
    saved = (await client.get(config_url)).json()
    assert saved["last_sync_status"] == "sent"
    assert saved["last_synced_at"]

    bot_code = 19024
    assert (await client.request("POST", sync_url)).json()[
        "delivery_status"
    ] == "failed"
    assert "新增作业提交：0" in messages[1]
    failed = (await client.get(config_url)).json()
    assert failed["last_sync_status"] == "failed"
    assert failed["last_synced_at"] == saved["last_synced_at"]


@pytest.mark.asyncio
async def test_teacher_access_and_org_isolation(
    db, client_as, course, regular_user, admin_user, other_org
):
    foreign = Course(
        course_uuid="course_foreign",
        org_id=other_org.id,
        name="Other course",
        open_to_contributors=False,
        description="",
        published=True,
        public=True,
        creation_date="",
        update_date="",
    )
    db.add(foreign)
    await db.commit()

    for caller, target in [(regular_user, course), (admin_user, foreign)]:
        client = client_as(caller)
        feishu = f"{PREFIX}/feishu/{target.course_uuid}"
        for method, url, body in [
            ("GET", f"{PREFIX}/dashboard/{target.course_uuid}", None),
            ("GET", feishu, None),
            ("PUT", feishu, {"webhook_url": WEBHOOK}),
            ("POST", f"{feishu}/sync-summary", None),
        ]:
            result = await client.request(method, url, json=body)
            assert result.status_code == 403, result.text
    wrong_context = await client_as(admin_user).get(
        f"{PREFIX}/dashboard/{course.course_uuid}?org_id={other_org.id}"
    )
    assert wrong_context.status_code == 403
