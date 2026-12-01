import base64
import hashlib

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.routers.ext import avatar_host
from src.routers.ext.deps import require_teacher
from src.security.api_token_utils import get_authenticated_non_api_token_user
from src.services.ext.content_tools.avatar import build_url


PLAYER_URL = "/api/v1/ext/avatar/player"


def make_app():
    app = FastAPI()
    app.include_router(avatar_host.router, prefix="/api/v1/ext")
    return app


def test_avatar_player_serves_built_html():
    response = TestClient(make_app()).get(PLAYER_URL)

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.headers["cache-control"] == "public, max-age=300"
    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert "frame-ancestors 'self'" in response.headers["content-security-policy"]
    assert "var LipSync" in response.text
    assert "decodeAudioData" in response.text
    assert "audio.currentTime + LEAD" in response.text
    assert "zh-CN-YunxiNeural" in response.text
    assert "__IMG_" not in response.text

    script = response.content.split(b"<script>", 1)[1].split(b"</script>", 1)[0]
    script_hash = base64.b64encode(hashlib.sha256(script).digest()).decode("ascii")
    assert f"script-src 'sha256-{script_hash}'" in response.headers["content-security-policy"]


def test_avatar_player_tries_next_path(monkeypatch, tmp_path):
    missing = tmp_path / "missing.html"
    installed = tmp_path / "avatar.html"
    installed.write_bytes(avatar_host.PLAYER_PATHS[0].read_bytes())
    monkeypatch.setattr(avatar_host, "PLAYER_PATHS", (missing, installed))

    response = TestClient(make_app()).get(PLAYER_URL)

    assert response.status_code == 200
    assert response.content == installed.read_bytes()


def test_avatar_player_reports_missing_build(monkeypatch, tmp_path):
    monkeypatch.setattr(avatar_host, "PLAYER_PATHS", (tmp_path / "avatar.html",))

    response = TestClient(make_app()).get(PLAYER_URL)

    assert response.status_code == 503
    assert "build_avatar.py" in response.json()["detail"]
    assert response.headers["cache-control"] == "no-store"


def test_avatar_preview_uses_same_script_encoding_as_append():
    app = make_app()
    app.dependency_overrides[get_authenticated_non_api_token_user] = lambda: None
    app.dependency_overrides[require_teacher] = lambda: None
    payload = {
        "script": "## 分数\n\n把蛋糕平均分成四份。",
        "title": "认识分数",
        "page_url": f"https://school.example{PLAYER_URL}",
    }

    response = TestClient(app).post("/api/v1/ext/avatar/preview?org_id=1", json=payload)

    assert response.status_code == 200
    assert response.json() == {"embed_url": build_url(**payload)["url"]}
