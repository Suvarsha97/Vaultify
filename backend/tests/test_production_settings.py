"""APP_ENV=production refuses development settings, so a careless deploy fails loudly."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

SAFE = {
    "app_env": "production",
    "jwt_secret": "x" * 48,
    "frontend_origin": "https://vaultify-web.example.azurecontainerapps.io",
    "app_base_url": "https://vaultify-web.example.azurecontainerapps.io",
    "email_mode": "console",
}


def _settings(**overrides) -> Settings:
    return Settings(_env_file=None, **{**SAFE, **overrides})


def test_safe_production_settings_are_accepted():
    assert _settings().is_production


@pytest.mark.parametrize(
    ("overrides", "problem"),
    [
        ({"jwt_secret": "dev-only-insecure-jwt-secret-change-me-in-env"}, "JWT_SECRET"),
        ({"jwt_secret": "short"}, "JWT_SECRET"),
        ({"frontend_origin": "http://localhost:5173"}, "FRONTEND_ORIGIN"),
        ({"app_base_url": "http://localhost:5173"}, "APP_BASE_URL"),
        ({"email_mode": "smtp", "smtp_username": "", "smtp_password": ""}, "SMTP"),
    ],
)
def test_unsafe_production_settings_stop_the_api(overrides, problem):
    with pytest.raises(ValidationError, match=problem):
        _settings(**overrides)


def test_development_keeps_its_defaults():
    assert not Settings(_env_file=None, app_env="development").is_production
