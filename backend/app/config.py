"""Application configuration, loaded from environment variables (and an optional .env file)."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- General ---
    app_name: str = "Rezeptsammlung"
    environment: str = "production"  # production | development | test
    public_base_url: str = "http://localhost:8000"
    database_url: str = "postgresql+psycopg://rezepte:rezepte@db:5432/rezepte"
    data_dir: Path = Path("/data")
    static_dir: Path = Path(__file__).parent / "static"
    log_level: str = "INFO"

    # --- Bootstrap admin (only used if no user exists yet) ---
    admin_email: str | None = None
    admin_password: SecretStr | None = None
    admin_name: str = "Admin"

    # --- Sessions / cookies ---
    cookie_secure: bool = True
    session_idle_days: int = 14
    session_absolute_days: int = 60
    # Extra origins allowed for state-changing requests (comma separated), e.g. the Vite dev server.
    extra_allowed_origins: str = ""

    # --- Abuse protection ---
    login_max_failures_per_account: int = 5
    login_max_failures_per_ip: int = 30
    login_window_minutes: int = 15
    api_rate_limit_per_minute: int = 600
    invite_valid_days: int = 7
    reset_valid_hours: int = 24

    # --- AI import ---
    ai_provider: str = "openai_compatible"  # openai_compatible | mock
    ai_base_url: str = "https://openrouter.ai/api/v1"
    ai_api_key: SecretStr | None = None
    ai_model: str = "google/gemini-2.5-flash"
    ai_timeout_seconds: float = 180.0
    ai_max_tokens: int = 4096
    ai_daily_page_limit: int = 200  # per user and 24h, 0 = unlimited
    import_max_upload_mb: int = 25
    import_max_files: int = 30
    import_max_pages: int = 100
    import_image_max_edge: int = 1600
    import_retention_hours: int = 48
    import_worker_threads: int = 1

    # --- Photos ---
    photo_max_edge: int = 1600

    # Max request body (bytes) for non-upload endpoints
    max_json_body_bytes: int = 1_000_000

    # HSTS (only sent when the request arrived via HTTPS)
    hsts_max_age: int = Field(default=31536000, ge=0)

    @property
    def is_test(self) -> bool:
        return self.environment == "test"

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "imports"

    @property
    def photo_dir(self) -> Path:
        return self.data_dir / "photos"

    @property
    def allowed_origins(self) -> set[str]:
        origins = {_origin(self.public_base_url)}
        for o in self.extra_allowed_origins.split(","):
            if o.strip():
                origins.add(_origin(o.strip()))
        return origins


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower()


@lru_cache
def get_settings() -> Settings:
    return Settings()
