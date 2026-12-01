"""Same-origin avatar player and teacher-only script preview.

Mount this router with prefix /ext on the v1 router, independently of the
authenticated ext router. The iframe navigates to /api/v1/ext/avatar/player
without an Authorization header. Preview has its own teacher dependency.
"""

import base64
import hashlib
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from src.routers.ext.deps import require_teacher
from src.security.api_token_utils import get_authenticated_non_api_token_user
from src.services.ext.content_tools.avatar import AvatarError, build_url

router = APIRouter()

PLAYER_PATHS = (
    Path(__file__).resolve().parents[4] / "avatar-page" / "avatar.html",
    Path("/app/avatar-page/avatar.html"),
)


@router.get("/avatar/player", response_class=HTMLResponse)
def avatar_player():
    for path in PLAYER_PATHS:
        try:
            html = path.read_bytes()
        except (FileNotFoundError, NotADirectoryError):
            continue
        _, tag, rest = html.partition(b"<script>")
        script, closing_tag, _ = rest.partition(b"</script>")
        if tag and closing_tag:
            break
    else:
        raise HTTPException(
            status_code=503,
            detail="Avatar player unavailable. Run apps/avatar-page/build_avatar.py "
            "or install the built file at /app/avatar-page/avatar.html.",
            headers={"Cache-Control": "no-store"},
        )

    # The HTML parser normalizes line endings before checking the inline hash.
    script = script.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    script_hash = base64.b64encode(hashlib.sha256(script).digest()).decode("ascii")
    return HTMLResponse(
        html,
        headers={
            "Cache-Control": "public, max-age=300",
            "Content-Security-Policy": (
                "default-src 'none'; base-uri 'none'; form-action 'none'; "
                "frame-ancestors 'self'; img-src data:; media-src blob:; "
                f"script-src 'sha256-{script_hash}'; style-src 'unsafe-inline'; "
                "connect-src https://my-edge-tts-proxy.zhuyizhang0.workers.dev"
            ),
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "SAMEORIGIN",
        },
    )


class AvatarPreviewRequest(BaseModel):
    script: str = Field(min_length=1, max_length=200_000)
    title: str | None = Field(default=None, max_length=200)
    page_url: str = Field(min_length=1, max_length=2000)


@router.post(
    "/avatar/preview",
    dependencies=[
        Depends(get_authenticated_non_api_token_user),
        Depends(require_teacher),
    ],
)
def avatar_preview(body: AvatarPreviewRequest):
    try:
        player = build_url(body.script, body.page_url, title=body.title)
    except AvatarError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"embed_url": player["url"]}
