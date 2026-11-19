from datetime import datetime, timezone

from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "service": "vaultify-api",
        "version": settings.app_version,
        "environment": settings.app_env,
        "time_utc": datetime.now(timezone.utc).isoformat(),
    }