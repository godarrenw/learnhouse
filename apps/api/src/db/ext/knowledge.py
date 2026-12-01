"""Course knowledge cards, their relationships, and the public API schemas."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field as Validate, StringConstraints
from sqlalchemy import JSON, CheckConstraint, Column, UniqueConstraint
from sqlmodel import Field, SQLModel

Difficulty = Literal["basic", "intermediate", "advanced"]
MasteryLevel = Literal["understand", "apply", "analyze"]
MasteryStatus = Literal["unlinked", "incomplete", "completed"]
RelationType = Literal["prerequisite", "related", "extends"]
Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]
Code = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)
]
ResourceId = Annotated[int, Validate(gt=0)]
Position = Annotated[float, Validate(ge=0, le=1_000_000)]
OrderIndex = Annotated[int, Validate(ge=0, le=2_147_483_647)]
Summary = Annotated[str, Validate(max_length=12000)]
Tags = dict[
    Literal["chapter", "knowledge", "case"],
    Annotated[list[Label], Validate(max_length=50)],
]


class KnowledgeNode(SQLModel, table=True):
    __tablename__ = "knowledge_node"
    __table_args__ = (
        UniqueConstraint("course_id", "code", name="uq_knowledge_node_course_code"),
        CheckConstraint(
            "difficulty IN ('basic', 'intermediate', 'advanced')",
            name="ck_knowledge_difficulty",
        ),
        CheckConstraint(
            "mastery_level IN ('understand', 'apply', 'analyze')",
            name="ck_knowledge_mastery",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    node_uuid: str = Field(unique=True, index=True)
    org_id: int = Field(foreign_key="organization.id", ondelete="CASCADE", index=True)
    course_id: int = Field(foreign_key="course.id", ondelete="CASCADE", index=True)
    chapter_id: int | None = Field(
        default=None, foreign_key="chapter.id", ondelete="SET NULL"
    )
    activity_id: int | None = Field(
        default=None, foreign_key="activity.id", ondelete="SET NULL"
    )
    code: str
    title: str
    summary: str = ""
    difficulty: str = "basic"
    mastery_level: str = "understand"
    tags_json: dict = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    position_x: float | None = None
    position_y: float | None = None
    order_index: int = 0
    created_at: str
    updated_at: str


class KnowledgeEdge(SQLModel, table=True):
    __tablename__ = "knowledge_edge"
    __table_args__ = (
        UniqueConstraint(
            "source_node_id",
            "target_node_id",
            "relation_type",
            name="uq_knowledge_edge_relation",
        ),
        CheckConstraint(
            "source_node_id <> target_node_id", name="ck_knowledge_edge_distinct_nodes"
        ),
        CheckConstraint(
            "relation_type IN ('prerequisite', 'related', 'extends')",
            name="ck_knowledge_relation",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    edge_uuid: str = Field(unique=True, index=True)
    org_id: int = Field(foreign_key="organization.id", ondelete="CASCADE", index=True)
    course_id: int = Field(foreign_key="course.id", ondelete="CASCADE", index=True)
    source_node_id: int = Field(
        foreign_key="knowledge_node.id", ondelete="CASCADE", index=True
    )
    target_node_id: int = Field(
        foreign_key="knowledge_node.id", ondelete="CASCADE", index=True
    )
    relation_type: str
    created_at: str


class KnowledgeNodeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chapter_id: ResourceId | None = None
    activity_id: ResourceId | None = None
    code: Code
    title: Label
    summary: Summary = ""
    difficulty: Difficulty = "basic"
    mastery_level: MasteryLevel = "understand"
    tags_json: Tags = Validate(default_factory=dict)
    position_x: Position | None = None
    position_y: Position | None = None
    order_index: OrderIndex = 0


class KnowledgeNodeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chapter_id: ResourceId | None = None
    activity_id: ResourceId | None = None
    code: Code = Validate(default=None)
    title: Label = Validate(default=None)
    summary: Summary = Validate(default=None)
    difficulty: Difficulty = Validate(default=None)
    mastery_level: MasteryLevel = Validate(default=None)
    tags_json: Tags = Validate(default=None)
    position_x: Position | None = None
    position_y: Position | None = None
    order_index: OrderIndex = Validate(default=None)


class KnowledgeNodeRead(KnowledgeNodeCreate):
    id: int
    node_uuid: str
    org_id: int
    course_id: int
    created_at: str
    updated_at: str
    activity_uuid: str | None = None
    chapter_name: str | None = None
    mastery_status: MasteryStatus = "unlinked"


class KnowledgeEdgeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_node_uuid: str
    target_node_uuid: str
    relation_type: RelationType = "prerequisite"


class KnowledgeEdgeRead(KnowledgeEdgeCreate):
    edge_uuid: str
    source_node_id: int
    target_node_id: int
    org_id: int
    course_id: int
    created_at: str


class KnowledgeActivityOption(BaseModel):
    id: int
    title: str


class KnowledgeChapterStats(BaseModel):
    chapter_id: int | None
    title: str | None
    node_count: int = 0
    completed_count: int = 0
    activities: list[KnowledgeActivityOption] = Validate(default_factory=list)


class KnowledgeGraphRead(BaseModel):
    course_uuid: str
    course_name: str
    nodes: list[KnowledgeNodeRead]
    edges: list[KnowledgeEdgeRead]
    chapters: list[KnowledgeChapterStats]


class KnowledgeBootstrapRead(BaseModel):
    created_nodes: int
    created_edges: int
    skipped_activities: int
