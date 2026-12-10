from fastapi import APIRouter, Request

from app.core.config import Settings
from app.models.schemas import ApplicationInfo

router = APIRouter()


@router.get("/", response_model=ApplicationInfo)
def get_application_info(request: Request) -> ApplicationInfo:
    settings: Settings = request.app.state.settings
    return ApplicationInfo(name=settings.app_name, environment=settings.app_env)
