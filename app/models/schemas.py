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
