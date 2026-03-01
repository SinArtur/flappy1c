from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BASE_DIR / ".env"


class Settings(BaseSettings):
    APP_NAME: str = "twa-leaderboard-backend"
    APP_ENV: str = "development"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    LOG_LEVEL: str = "INFO"

    DATABASE_URL: str = "sqlite:///./data/app.db"

    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""
    TELEGRAM_WEBAPP_MAX_AGE_SEC: int = 3600
    TELEGRAM_API_TIMEOUT_SEC: float = 10.0

    ADMIN_SECRET: str = "change-me"

    SCORE_MIN: int = 0
    SCORE_MAX: int = 500_000
    SCORE_SUBMIT_MIN_INTERVAL_SEC: int = 3
    SCORE_SUBMIT_MAX_PER_MINUTE: int = 20
    SCORE_MAX_DELTA_BASE: int = 200
    SCORE_MAX_INCREASE_PER_SEC: int = 20

    LEADERBOARD_DEFAULT_LIMIT: int = 5
    LEADERBOARD_MAX_LIMIT: int = 100

    TOP_SIZE: int = 5
    TOP_PUBLISH_COOLDOWN_SEC: int = 60

    CORS_ORIGINS: str = "*"

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def database_url_resolved(self) -> str:
        url = self.DATABASE_URL
        if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
            relative = Path(url.replace("sqlite:///", "", 1))
            if not relative.is_absolute():
                absolute = (BASE_DIR / relative).resolve()
            else:
                absolute = relative
            return f"sqlite:///{absolute.as_posix()}"
        return url

    @property
    def cors_origins_list(self) -> list[str]:
        raw = self.CORS_ORIGINS.strip()
        if raw == "*":
            return ["*"]
        return [x.strip() for x in raw.split(",") if x.strip()]


settings = Settings()
