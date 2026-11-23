"""Pick the AI provider named in .env (AI_PROVIDER)."""

from functools import lru_cache

from app.ai.azure_provider import AzureProvider
from app.ai.fake_provider import FakeProvider
from app.ai.provider import AIProvider
from app.core.config import get_settings


def get_provider() -> AIProvider:
    settings = get_settings()
    if settings.ai_provider == "fake":
        return FakeProvider(mode=settings.fake_ai_mode, slow_seconds=settings.fake_slow_seconds)
    if settings.ai_provider == "azure":
        return _azure_provider()
    raise RuntimeError(f"Unknown AI_PROVIDER '{settings.ai_provider}' (use 'fake' or 'azure')")


@lru_cache
def _azure_provider() -> AzureProvider:
    """One Azure client for the whole app (it keeps its HTTPS connections open)."""
    return AzureProvider()
