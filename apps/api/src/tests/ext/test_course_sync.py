import base64
import hashlib
import socket
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from src.core.events.database import get_db_session
from src.db.courses.activities import Activity, ActivityTypeEnum
from src.db.courses.activity_versions import ActivityVersion
from src.db.courses.assignments import Assignment
from src.db.courses.chapters import Chapter
from src.db.courses.courses import Course
from src.routers.ext import course_sync
from src.security.api_token_utils import get_authenticated_non_api_token_user
from src.services.ext.course_sync import git_source
from src.services.ext.course_sync.parser import SyncError, read_directory, read_zip

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jR1sAAAAASUVORK5CYII="
)
PDF = b"%PDF-1.4\n%%EOF\n"
HTML = b"<!doctype html><button onclick=\"this.textContent='Done'\">Start</button>"
KNOWLEDGE = (
    "知识点正文\n\n> [!info] 提示\n\n[[FLIP:问题|答案]]\n\n![图](figs/diagram.png)\n"
)
FILES = {
    "01_课件PDF/第1章_课件.pdf": PDF,
    "02_讲课讲义/第1章_绪论/讲义.md": "# 讲义\n\n讲义正文",
    "03_知识点/ch01-intro/chapter.yaml": (
        "chapter: 1\ntitle: 绪论\npages:\n"
        "  - {file: p2.md, title: 第二页}\n  - {file: p1.md, title: 第一页}\n"
    ),
    "03_知识点/ch01-intro/p1.md": KNOWLEDGE,
    "03_知识点/ch01-intro/p2.md": "第二页正文",
    "03_知识点/ch01-intro/figs/diagram.png": PNG,
    "04_数字人/ch01-讲稿.md": "# 讲稿\n\n欢迎学习第一章。",
    "05_音视频/ch01.md": "TODO",
    "06_demo/ch01/demo.html": HTML,
    "07_作业/第7章_练习.md": "# 课后练习\n\n回答三个问题。",
}


def zip_bytes(files=None):
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        for path, data in (FILES if files is None else files).items():
            archive.writestr(f"idsr-course-main/{path}", data)
    return stream.getvalue()


@pytest.fixture
def client_for(db):
    course_sync._cache.clear()

    def make_client(user):
        app = FastAPI()
        app.include_router(course_sync.router, prefix="/ext/course-sync")
        app.dependency_overrides[get_db_session] = lambda: db
        app.dependency_overrides[get_authenticated_non_api_token_user] = lambda: user
        return AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        )

    yield make_client
    course_sync._cache.clear()


async def preview_zip(client, course_uuid, data=None):
    return await client.post(
        f"/ext/course-sync/preview-zip/{course_uuid}",
        files={"file": ("course.zip", data or zip_bytes(), "application/zip")},
    )


async def apply(client, course_uuid, plan, **extra):
    return await client.post(
        f"/ext/course-sync/apply/{course_uuid}",
        json={
            "plan_token": plan["plan_token"],
            "items": [
                {"source_path": item["source_path"]}
                for chapter in plan["chapters"]
                for item in chapter["entries"]
            ],
            **extra,
        },
    )


def test_reads_zip_and_local_idsr_layout(tmp_path):
    for path, data in FILES.items():
        file = tmp_path / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data.encode() if isinstance(data, str) else data)

    source = read_zip(zip_bytes())
    assert source == read_directory(tmp_path)
    assert source.ignored == ["05_音视频/ch01.md"]
    assert [item.name for item in source.items if item.category == "knowledge"] == [
        "讲义",
        "第二页",
        "第一页",
    ]
    assert {item.chapter for item in source.items} == {"第1章 绪论", "第7章"}
    page = next(item for item in source.items if item.name == "第一页")
    assert page.content_hash == hashlib.sha256(KNOWLEDGE.encode()).hexdigest()
    assert page.images == {"figs/diagram.png": PNG}


def test_rejects_zip_path_traversal():
    with pytest.raises(SyncError, match="Invalid relative path"):
        read_zip(zip_bytes({"../03_知识点/leak.md": "invalid"}))


async def test_preview_apply_and_repeat(
    db, course, admin_user, client_for, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    async with client_for(admin_user) as client:
        first = await preview_zip(client, course.course_uuid)
        assert first.status_code == 200, first.text
        plan = first.json()
        assert [chapter["name"] for chapter in plan["chapters"]] == [
            "第1章 绪论",
            "第7章",
        ]
        assert {
            entry["action"]
            for chapter in plan["chapters"]
            for entry in chapter["entries"]
        } == {"create"}

        response = await apply(client, course.course_uuid, plan)
        assert response.status_code == 200, response.text
        result = response.json()
        assert (
            result["chapters_created"],
            result["created"],
            result["updated"],
            result["skipped"],
        ) == (2, 7, 0, 0)

        activities = {row.name: row for row in (await db.exec(select(Activity))).all()}
        assert all(not activity.published for activity in activities.values())
        assert {node["type"] for node in activities["第一页"].content["content"]} >= {
            "calloutInfo",
            "flipcard",
            "blockImage",
        }
        assert activities["ch01-讲稿"].content["content"][0]["type"] == "blockEmbed"
        assert activities["demo"].activity_type == ActivityTypeEnum.TYPE_DOCUMENT
        assert activities["demo"].content["filename"].endswith("_documenthtml.txt")
        assert activities["第1章_课件"].content["filename"].endswith(".pdf")
        assignment = (await db.exec(select(Assignment))).one()
        assert not assignment.published
        assert "回答三个问题" in assignment.description

        repeat = await preview_zip(client, course.course_uuid)
        assert {
            entry["reason"]
            for chapter in repeat.json()["chapters"]
            for entry in chapter["entries"]
        } == {"unchanged"}
        repeated = await apply(client, course.course_uuid, repeat.json())
        assert repeated.status_code == 200, repeated.text
        assert repeated.json()["skipped"] == 7

        changed = await preview_zip(
            client,
            course.course_uuid,
            zip_bytes(
                {
                    **FILES,
                    "03_知识点/ch01-intro/p1.md": KNOWLEDGE + "\n新增一段。\n",
                }
            ),
        )
        assert changed.status_code == 200, changed.text
        plan = changed.json()
        changed_entries = [
            entry
            for chapter in plan["chapters"]
            for entry in chapter["entries"]
            if entry["action"] == "update"
        ]
        assert [entry["activity_name"] for entry in changed_entries] == ["第一页"]
        updated = await apply(client, course.course_uuid, plan, publish=True)
        assert updated.status_code == 200, updated.text
        assert updated.json()["updated"] == 7
        assert [row["activity_uuid"] for row in result["links"]] == [
            row["activity_uuid"] for row in updated.json()["links"]
        ]
        assert len((await db.exec(select(Chapter))).all()) == 2
        assert len((await db.exec(select(Activity))).all()) == 7
        assert len((await db.exec(select(ActivityVersion))).all()) == 1
        assert all(
            activity.published for activity in (await db.exec(select(Activity))).all()
        )
        assert (await db.exec(select(Assignment))).one().published


async def test_selected_file_and_renamed_chapter(db, course, admin_user, client_for):
    async with client_for(admin_user) as client:
        plan = (await preview_zip(client, course.course_uuid)).json()
        selected = [
            {"source_path": "03_知识点/ch01-intro/p2.md", "chapter_name": "导论"}
        ]
        response = await apply(client, course.course_uuid, plan, items=selected)
        assert response.status_code == 200, response.text
        assert response.json()["created"] == 1
        assert (await db.exec(select(Chapter))).one().name == "导论"
        assert (await db.exec(select(Activity))).one().name == "第二页"
        retry = await apply(client, course.course_uuid, plan, items=selected)
        assert retry.json()["skipped"] == 1


async def test_apply_rolls_back_on_invalid_document(
    db, course, admin_user, client_for, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    async with client_for(admin_user) as client:
        plan = (
            await preview_zip(
                client,
                course.course_uuid,
                zip_bytes(
                    {
                        "01_课件PDF/ch01.pdf": PDF,
                        "06_demo/ch01/broken.html": b"not HTML",
                    }
                ),
            )
        ).json()
        response = await apply(client, course.course_uuid, plan)
        assert response.status_code == 415, response.text
        assert (await db.exec(select(Chapter))).all() == []
        assert (await db.exec(select(Activity))).all() == []
        assert list(tmp_path.rglob("*.pdf")) == []


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/org/repo",
        "file:///tmp/repo",
        "--upload-pack=sh",
        "https://user@github.com/org/repo",
        "https://github.com/org/repo;id",
        "https://github.com/org/repo%0a",
        "https://127.0.0.1/repo",
    ],
)
async def test_invalid_git_url(course, admin_user, client_for, url, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("An invalid URL must be rejected before DNS or process execution")

    monkeypatch.setattr(git_source.socket, "getaddrinfo", unexpected)
    async with client_for(admin_user) as client:
        response = await client.post(
            f"/ext/course-sync/preview-git/{course.course_uuid}",
            json={"repo_url": url},
        )
        assert response.status_code == 400


def test_git_pins_address_and_parses_subdirectory(monkeypatch):
    monkeypatch.setattr(git_source, "_public_address", lambda host: "8.8.8.8")

    class Clone:
        def __init__(self, args, **kwargs):
            assert "http.curloptResolve=example.org:443:8.8.8.8" in args
            assert "http.followRedirects=false" in args
            assert args[-5:-1] == [
                "--branch",
                "feature/course",
                "--",
                "https://example.org/org/repo",
            ]
            assert kwargs["env"]["GIT_ALLOW_PROTOCOL"] == "https"
            file = Path(args[-1]) / "package" / "03_知识点" / "ch01_intro.md"
            file.parent.mkdir(parents=True)
            file.write_text("# Git page", encoding="utf-8")

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            pass

        def wait(self, timeout):
            return 0

    monkeypatch.setattr(git_source.subprocess, "Popen", Clone)
    source = git_source.read_git(
        "https://example.org/org/repo", "feature/course", "package"
    )
    assert [(item.chapter, item.name) for item in source.items] == [
        ("第1章", "Git page")
    ]


def test_git_blocks_host_resolving_to_private_address(monkeypatch):
    monkeypatch.setattr(
        git_source.socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.1", 443))
        ],
    )
    with pytest.raises(SyncError, match="public addresses"):
        git_source.read_git("https://example.org/org/repo")


async def assert_all_forbidden(client, course_uuid):
    assert (await preview_zip(client, course_uuid)).status_code == 403
    git = await client.post(
        f"/ext/course-sync/preview-git/{course_uuid}",
        json={"repo_url": "file:///invalid"},
    )
    assert git.status_code == 403
    apply_response = await client.post(
        f"/ext/course-sync/apply/{course_uuid}",
        json={
            "plan_token": "fake-token",
            "items": [{"source_path": "course.md"}],
        },
    )
    assert apply_response.status_code == 403


async def test_regular_user_forbidden(course, regular_user, client_for):
    async with client_for(regular_user) as client:
        await assert_all_forbidden(client, course.course_uuid)


async def test_teacher_without_course_update_is_forbidden(
    db, course, regular_user, user_role, client_for
):
    user_role.rights = {**user_role.rights, "dashboard": {"action_access": True}}
    db.add(user_role)
    await db.commit()
    async with client_for(regular_user) as client:
        await assert_all_forbidden(client, course.course_uuid)


async def test_cross_org_forbidden(db, course, other_org, admin_user, client_for):
    foreign_course = Course(
        **{
            **course.model_dump(exclude={"id"}),
            "org_id": other_org.id,
            "course_uuid": "course_other_org",
        }
    )
    db.add(foreign_course)
    await db.commit()
    async with client_for(admin_user) as client:
        await assert_all_forbidden(client, foreign_course.course_uuid)
