from datetime import datetime, timezone

from fastapi import APIRouter, Response, status

from app.core.config import get_settings
from app.db.session import check_database

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    """Liveness: the API process is running."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": "vaultify-api",
        "version": settings.app_version,
        "environment": settings.app_env,
        "time_utc": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/ready")
def ready(response: Response) -> dict:
    """Readiness: the API can reach PostgreSQL and is able to serve real requests."""
    database_up = check_database()
    if not database_up:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "ready" if database_up else "not_ready",
        "database": "up" if database_up else "down",
    }
