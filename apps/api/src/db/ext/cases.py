"""Course-scoped manufacturing AI cases and their API schemas."""

from enum import Enum
from typing import Annotated

from pydantic import (
    AfterValidator,
    AnyHttpUrl,
    StringConstraints,
    TypeAdapter,
    field_validator,
)
from sqlalchemy import JSON, Column, ForeignKey, Index, Integer
from sqlmodel import Field, SQLModel


class CaseDifficulty(str, Enum):
    BASIC = "basic"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


def _http_url(value: str) -> str:
    url = _http_url_adapter.validate_python(value)
    if url.username or url.password:
        raise ValueError("Resource URLs cannot contain credentials")
    return str(url)


_http_url_adapter = TypeAdapter(AnyHttpUrl)
CaseUrl = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=2048),
    AfterValidator(_http_url),
]
CaseTitle = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
CaseIndustry = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]
CaseTag = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]


class CourseCaseBase(SQLModel):
    chapter_id: int | None = None
    title: str
    industry: str = "general"
    difficulty: CaseDifficulty = CaseDifficulty.BASIC
    summary: str = ""
    problem_statement: str = ""
    dataset_url: str | None = None
    code_repo_url: str | None = None
    notebook_url: str | None = None
    demo_url: str | None = None
    tags_json: list[str] = Field(default_factory=list, sa_type=JSON, nullable=False)
    order_index: int = 0
    published: bool = False


class CourseCase(CourseCaseBase, table=True):
    __tablename__ = "course_case"
    __table_args__ = (
        Index("ix_course_case_course_published", "course_id", "published"),
    )

    id: int | None = Field(default=None, primary_key=True)
    case_uuid: str = Field(unique=True, index=True)
    org_id: int = Field(foreign_key="organization.id", ondelete="CASCADE", index=True)
    course_id: int = Field(foreign_key="course.id", ondelete="CASCADE")
    chapter_id: int | None = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("chapter.id", ondelete="SET NULL")),
    )
    created_at: str
    updated_at: str


class CourseCaseCreate(CourseCaseBase):
    title: CaseTitle
    industry: CaseIndustry = "general"
    chapter_id: int | None = Field(default=None, gt=0, le=2147483647)
    summary: str = Field(default="", max_length=2000)
    problem_statement: str = Field(default="", max_length=20000)
    dataset_url: CaseUrl | None = None
    code_repo_url: CaseUrl | None = None
    notebook_url: CaseUrl | None = None
    demo_url: CaseUrl | None = None
    tags_json: list[CaseTag] = Field(default_factory=list, max_length=30)
    order_index: int = Field(default=0, ge=0, le=2147483647)


class CourseCaseUpdate(SQLModel):
    title: CaseTitle | None = None
    industry: CaseIndustry | None = None
    difficulty: CaseDifficulty | None = None
    chapter_id: int | None = Field(default=None, gt=0, le=2147483647)
    summary: str | None = Field(default=None, max_length=2000)
    problem_statement: str | None = Field(default=None, max_length=20000)
    dataset_url: CaseUrl | None = None
    code_repo_url: CaseUrl | None = None
    notebook_url: CaseUrl | None = None
    demo_url: CaseUrl | None = None
    tags_json: list[CaseTag] | None = Field(default=None, max_length=30)
    order_index: int | None = Field(default=None, ge=0, le=2147483647)
    published: bool | None = None

    @field_validator(
        "title",
        "industry",
        "difficulty",
        "summary",
        "problem_statement",
        "tags_json",
        "order_index",
        "published",
    )
    @classmethod
    def _reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")
        return value


class CourseCaseRead(CourseCaseBase):
    id: int
    case_uuid: str
    org_id: int
    course_id: int
    created_at: str
    updated_at: str
