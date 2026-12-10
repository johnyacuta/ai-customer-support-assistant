import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.models.schemas import HealthStatus, ReadinessStatus

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health", response_model=HealthStatus)
def health() -> HealthStatus:
    return HealthStatus(status="ok")


@router.get("/ready", response_model=ReadinessStatus)
def readiness(request: Request) -> JSONResponse | ReadinessStatus:
    dependencies: dict[str, str] = {}
    engine = request.app.state.engine
    vector_store = request.app.state.vector_store

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        dependencies["sqlite"] = "available"
    except SQLAlchemyError:
        logger.exception("Readiness check failed", extra={"dependency": "sqlite"})
        dependencies["sqlite"] = "unavailable"

    try:
        vector_store.check_health()
        dependencies["chroma"] = "available"
    except Exception:
        logger.exception("Readiness check failed", extra={"dependency": "chroma"})
        dependencies["chroma"] = "unavailable"

    if "unavailable" in dependencies.values():
        return JSONResponse(
            status_code=503,
            content=ReadinessStatus(
                status="not_ready",
                dependencies=dependencies,
            ).model_dump(),
        )

    return ReadinessStatus(status="ready", dependencies=dependencies)
