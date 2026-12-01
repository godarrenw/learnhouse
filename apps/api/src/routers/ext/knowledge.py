from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.ext.knowledge import (
    KnowledgeBootstrapRead,
    KnowledgeEdge,
    KnowledgeEdgeCreate,
    KnowledgeEdgeRead,
    KnowledgeGraphRead,
    KnowledgeNode,
    KnowledgeNodeCreate,
    KnowledgeNodeRead,
    KnowledgeNodeUpdate,
)
from src.db.users import PublicUser
from src.security.api_token_utils import get_authenticated_non_api_token_user
from src.services.ext.knowledge import graph
from src.services.ext.knowledge.export import render_html, render_markdown

router = APIRouter(prefix="/knowledge", tags=["ext"])
DB = Annotated[AsyncSession, Depends(get_db_session)]
User = Annotated[PublicUser, Depends(get_authenticated_non_api_token_user)]


@router.get(
    "/graph/{course_uuid}",
    summary="Read the course knowledge graph",
    description="Returns chapter totals and activity completion for the signed-in learner.",
    responses={403: {"description": "Course access denied"}},
)
async def read_graph(
    request: Request,
    response: Response,
    course_uuid: str,
    db: DB,
    user: User,
    teacher_view: bool = False,
) -> KnowledgeGraphRead:
    course = await graph.authorize_course(
        request, db, user, course_uuid, teacher=teacher_view
    )
    response.headers["Cache-Control"] = "private, no-store"
    return await graph.read_graph(request, db, course, user, teacher=teacher_view)


@router.post(
    "/nodes/{course_uuid}",
    status_code=201,
    summary="Create a knowledge card",
    description="Creates a card with a course-unique code.",
    responses={
        403: {"description": "Course update access denied"},
        409: {"description": "Card code already exists"},
    },
)
async def create_node(
    request: Request, course_uuid: str, payload: KnowledgeNodeCreate, db: DB, user: User
) -> KnowledgeNodeRead:
    course = await graph.authorize_course(request, db, user, course_uuid, teacher=True)
    return await graph.create_node(db, course, payload)


@router.patch(
    "/nodes/{node_uuid}",
    summary="Edit a knowledge card",
    description="Updates only the supplied fields of a card.",
    responses={
        403: {"description": "Course update access denied"},
        409: {"description": "Card code already exists"},
    },
)
async def update_node(
    request: Request, node_uuid: str, payload: KnowledgeNodeUpdate, db: DB, user: User
) -> KnowledgeNodeRead:
    course_uuid = await graph.get_course_for_resource(db, KnowledgeNode, node_uuid)
    course = await graph.authorize_course(request, db, user, course_uuid, teacher=True)
    return await graph.update_node(db, course, node_uuid, payload)


@router.delete(
    "/nodes/{node_uuid}",
    status_code=204,
    summary="Delete a knowledge card",
    description="Removes the card and all of its relationships.",
    responses={403: {"description": "Course update access denied"}},
)
async def delete_node(request: Request, node_uuid: str, db: DB, user: User) -> Response:
    course_uuid = await graph.get_course_for_resource(db, KnowledgeNode, node_uuid)
    course = await graph.authorize_course(request, db, user, course_uuid, teacher=True)
    await graph.delete_node(db, course, node_uuid)
    return Response(status_code=204)


@router.post(
    "/edges/{course_uuid}",
    status_code=201,
    summary="Create a knowledge relationship",
    description="Links two cards in the course and checks prerequisite cycles.",
    responses={
        403: {"description": "Course update access denied"},
        409: {"description": "Relationship already exists"},
    },
)
async def create_edge(
    request: Request, course_uuid: str, payload: KnowledgeEdgeCreate, db: DB, user: User
) -> KnowledgeEdgeRead:
    course = await graph.authorize_course(request, db, user, course_uuid, teacher=True)
    return await graph.save_edge(db, course, payload)


@router.patch(
    "/edges/{edge_uuid}",
    summary="Edit a knowledge relationship",
    description="Replaces the endpoints or type while preserving the relationship identity.",
    responses={
        403: {"description": "Course update access denied"},
        409: {"description": "Relationship already exists"},
    },
)
async def update_edge(
    request: Request, edge_uuid: str, payload: KnowledgeEdgeCreate, db: DB, user: User
) -> KnowledgeEdgeRead:
    course_uuid = await graph.get_course_for_resource(db, KnowledgeEdge, edge_uuid)
    course = await graph.authorize_course(request, db, user, course_uuid, teacher=True)
    return await graph.save_edge(db, course, payload, edge_uuid=edge_uuid)


@router.delete(
    "/edges/{edge_uuid}",
    status_code=204,
    summary="Delete a knowledge relationship",
    description="Removes the selected relationship from the course graph.",
    responses={403: {"description": "Course update access denied"}},
)
async def delete_edge(request: Request, edge_uuid: str, db: DB, user: User) -> Response:
    course_uuid = await graph.get_course_for_resource(db, KnowledgeEdge, edge_uuid)
    course = await graph.authorize_course(request, db, user, course_uuid, teacher=True)
    await graph.delete_edge(db, course, edge_uuid)
    return Response(status_code=204)


@router.post(
    "/bootstrap/{course_uuid}",
    summary="Initialize cards from the curriculum",
    description="Creates cards and prerequisite links in course order, preserving existing cards.",
    responses={403: {"description": "Course update access denied"}},
)
async def bootstrap(
    request: Request, course_uuid: str, db: DB, user: User
) -> KnowledgeBootstrapRead:
    course = await graph.authorize_course(request, db, user, course_uuid, teacher=True)
    return await graph.bootstrap(db, course)


@router.get(
    "/export/{course_uuid}",
    summary="Export the course knowledge card document",
    description="Downloads Markdown or standalone, print-ready HTML.",
    responses={
        403: {"description": "Course update access denied"},
        200: {"content": {"text/markdown": {}, "text/html": {}}},
    },
    response_class=Response,
)
async def export_graph(
    request: Request,
    course_uuid: str,
    db: DB,
    user: User,
    format: Literal["markdown", "html"] = "markdown",
) -> Response:
    course = await graph.authorize_course(request, db, user, course_uuid, teacher=True)
    result = await graph.read_graph(request, db, course, user, teacher=True)
    stem = "course-knowledge"
    if format == "html":
        content, media_type, suffix = render_html(result), "text/html", "html"
    else:
        content, media_type, suffix = render_markdown(result), "text/markdown", "md"
    return Response(
        content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{stem}.{suffix}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
        },
    )
