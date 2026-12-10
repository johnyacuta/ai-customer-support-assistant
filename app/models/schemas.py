from typing import Literal

from pydantic import BaseModel


class ApplicationInfo(BaseModel):
    name: str
    environment: str


class HealthStatus(BaseModel):
    status: Literal["ok"]


class ReadinessStatus(BaseModel):
    status: Literal["ready", "not_ready"]
    dependencies: dict[str, Literal["available", "unavailable"]]
