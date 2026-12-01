from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from src.db.ext.tutor import TutorMode


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)
    ]


class AskRequest(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]
    mode: TutorMode = "qa"
    activity_uuid: str | None = Field(default=None, max_length=100)
    history: list[HistoryMessage] = Field(default_factory=list, max_length=12)
    language: Literal["zh", "en"] = "zh"


class Citation(BaseModel):
    number: int
    chunk_uuid: str
    activity_uuid: str
    chapter_name: str
    activity_name: str
    excerpt: str


class InteractionRead(BaseModel):
    interaction_uuid: str
    mode: TutorMode
    question: str
    answer: str
    citations: list[Citation]
    helpful: bool | None
    created_at: str


class AskResponse(InteractionRead):
    used_llm: bool


class FeedbackRequest(BaseModel):
    helpful: bool = Field(strict=True)


class IndexStatus(BaseModel):
    chunk_count: int
    activity_count: int
    indexed_at: str | None


class KeywordCount(BaseModel):
    keyword: str
    count: int


class RecentQuestion(BaseModel):
    interaction_uuid: str
    question: str
    mode: TutorMode
    helpful: bool | None
    created_at: str


class Insights(BaseModel):
    index: IndexStatus
    total_questions: int
    active_students: int
    keywords: list[KeywordCount]
    recent_questions: list[RecentQuestion]
    feedback_count: int
    helpful_count: int
    satisfaction_rate: float | None
