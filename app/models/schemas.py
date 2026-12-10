from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ApplicationInfo(BaseModel):
    name: str
    environment: str


class HealthStatus(BaseModel):
    status: Literal["ok"]


class ReadinessStatus(BaseModel):
    status: Literal["ready", "not_ready"]
    dependencies: dict[str, Literal["available", "unavailable"]]


class AskRequest(BaseModel):
    question: str = Field(min_length=1)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        question = value.strip()
        if not question:
            raise ValueError("Question must not be empty")
        return question


class AnswerSource(BaseModel):
    citation_id: int
    source: str
    chunk_index: int | None


class AskResponse(BaseModel):
    answer: str
    sources: list[AnswerSource]
    insufficient_information: bool


class ConversationResponse(BaseModel):
    id: int
    created_at: datetime
    updated_at: datetime


class MessageRequest(BaseModel):
    content: str = Field(min_length=1)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        content = value.strip()
        if not content:
            raise ValueError("Message content must not be empty")
        return content


class MessageResponse(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    sources: list[AnswerSource] | None = None
    insufficient_information: bool | None = None


class ConversationDetailResponse(ConversationResponse):
    messages: list[MessageResponse]


class MessageSubmissionResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse
