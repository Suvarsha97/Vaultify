"""App settings, loaded from the .env file at the repository root."""

from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = "development"
    app_version: str = "0.1.0"
    frontend_origin: str = "http://localhost:5173"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://vaultify:vaultify@localhost:5432/vaultify"

    # Development-only default (32+ characters). Set a real random value in .env.
    jwt_secret: str = "dev-only-insecure-jwt-secret-change-me-in-env"
    jwt_expire_minutes: int = 120
    agent_api_key: str = "change-me"

    # ---------- Sign-in protection ----------
    rate_limit_enabled: bool = True  # tests switch this off; see app/core/rate_limit.py
    login_max_failures: int = 5  # wrong passwords in a row before the account is locked
    login_lock_minutes: int = 15

    # ---------- Smart incident detection ----------
    # A suspected incident: at least INCIDENT_MIN_TICKETS similar tickets from at least
    # INCIDENT_MIN_CUSTOMERS different customers within INCIDENT_WINDOW_MINUTES. Similarity is
    # the cosine of the tickets' embeddings; calibrate it for your embedding model with
    # python -m app.eval.incident_calibration before relying on it.
    incidents_enabled: bool = True
    incident_window_minutes: int = 30
    incident_similarity: float = 0.80
    incident_min_tickets: int = 5
    incident_min_customers: int = 5
    # Only tickets about the same product (cards, payments...) can belong together.
    incident_same_product: bool = True

    # ---------- AI ----------
    # Ask the AI for a persona when a demo banking profile is created (only with Azure).
    profile_ai_enabled: bool = True
    ai_provider: str = "fake"  # "fake" now; "azure" once credentials arrive
    fake_ai_mode: str = "normal"  # normal | slow | timeout | quota | invalid_output
    fake_slow_seconds: float = 9.0  # how long "slow" mode waits
    slow_call_ms: int = 8000  # calls slower than this count as slow on the dashboard
    triage_prompt_version: str = "triage-v1"

    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_chat_deployment: str = "gpt-4o"
    azure_openai_embedding_deployment: str = "text-embedding-3-small"
    azure_timeout_seconds: float = 30.0  # longer than this counts as a timeout
    # Price per million tokens in US dollars, for cost estimates in the evaluation report.
    # Defaults: gpt-4o Global Standard list prices; check Azure's pricing page for yours.
    ai_price_input_per_million: float = 2.50
    ai_price_output_per_million: float = 10.00

    # ---------- Policy search ----------
    # auto: embeddings when AI_PROVIDER=azure and the index is built, keywords otherwise.
    retriever: str = "auto"  # auto | keyword | embedding
    # Raw embedding similarity -> the 0-1 match score the app uses (calibrated in Phase Z4).
    embedding_score_floor: float = 0.10  # similarity at or below this scores 0
    embedding_score_ceiling: float = 0.50  # similarity at or above this scores 1
    embedding_intent_bonus: float = 0.10  # extra for pages written for the ticket's intent

    upload_dir: str = "data/uploads"
    max_upload_mb: int = 50
    # Shared file storage: Azure Blob Storage when a connection string is set ("auto"),
    # or "local" to force data/uploads on this computer. Never commit the connection string.
    storage_backend: str = "auto"
    azure_storage_connection_string: str = ""
    blob_container_attachments: str = "attachments"
    blob_container_quarantine: str = "quarantine"
    # Malware scanning: "clamav" (the ClamAV daemon) or "disabled". Without a working
    # scanner, uploads stay in quarantine and nobody can download them.
    malware_scanner: str = "clamav"
    clamav_host: str = "localhost"
    clamav_port: int = 3310
    scan_timeout_seconds: int = 30

    # ---- Accounts ----
    # Email domains allowed for every account (comma-separated), e.g. "gmail.com".
    allowed_email_domains: str = "gmail.com"

    @property
    def email_domains(self) -> list[str]:
        return [d.strip().lower() for d in self.allowed_email_domains.split(",") if d.strip()]

    # ---- Email ----
    # console: emails are saved as .eml files in email_outbox_dir (nothing is sent).
    # smtp:    emails are really sent, e.g. through Gmail with an App Password.
    email_mode: str = "console"
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str = ""  # the Gmail address that sends the emails
    smtp_password: str = ""  # its 16-character App Password (never commit it)
    email_from_name: str = "Vaultify Support"
    # Where customer replies go. Empty = the sending address (one inbox for everything).
    email_reply_to: str = ""
    email_outbox_dir: str = "data/outbox"
    app_base_url: str = "http://localhost:5173"  # links in emails point here
    email_links: bool = True  # false: emails name the website instead of linking to it

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @model_validator(mode="after")
    def production_is_safe(self) -> "Settings":
        """With APP_ENV=production the API refuses to start on development settings."""
        if not self.is_production:
            return self
        problems = []
        if self.jwt_secret.startswith("dev-only") or len(self.jwt_secret) < 32:
            problems.append("JWT_SECRET must be your own random value of 32+ characters")
        for name in ("frontend_origin", "app_base_url"):
            if not getattr(self, name).startswith("https://"):
                problems.append(f"{name.upper()} must be an https:// address")
        if self.email_mode == "smtp" and not (self.smtp_username and self.smtp_password):
            problems.append("EMAIL_MODE=smtp needs SMTP_USERNAME and SMTP_PASSWORD")
        if problems:
            raise ValueError("Unsafe production settings: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
