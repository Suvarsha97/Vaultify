"""Pick the AI provider named in .env (AI_PROVIDER)."""

from app.ai.fake_provider import FakeProvider
from app.ai.provider import AIProvider
from app.core.config import get_settings


def get_provider() -> AIProvider:
    settings = get_settings()
    if settings.ai_provider == "fake":
        return FakeProvider(mode=settings.fake_ai_mode, slow_seconds=settings.fake_slow_seconds)
    if settings.ai_provider == "azure":
        raise RuntimeError(
            "The Azure provider is added when the Azure OpenAI credentials arrive. "
            "Set AI_PROVIDER=fake until then."
        )
    raise RuntimeError(f"Unknown AI_PROVIDER '{settings.ai_provider}' (use 'fake' or 'azure')")
