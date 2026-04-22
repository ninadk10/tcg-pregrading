"""Central configuration — reads from environment variables / .env file."""

from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # ── Application ───────────────────────────────────────────────────────────
    env: str = "development"
    log_level: str = "INFO"
    tcg_pregrading: str = "tcg_pregrading"

    # ── Data paths ────────────────────────────────────────────────────────────
    data_dir: str = "data"
    raw_data_dir: str = "data/raw"
    processed_data_dir: str = "data/processed"
    artifacts_dir: str = "artifacts"

    # ── External API credentials ──────────────────────────────────────────────
    anthropic_api_key: SecretStr | None = None
    psa_api_key: SecretStr | None = None
    psa_api_base_url: str = "https://api.psacard.com/publicapi"
    app_id: SecretStr | None = None
    cert_id: SecretStr | None = None

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """Ensure log level is valid."""
        valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if v.upper() not in valid:
            raise ValueError(f"log_level must be one of {valid}")
        return v.upper()

    @property
    def is_production(self) -> bool:
        """True when running in production."""
        return self.env.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (singleton pattern)."""
    return Settings()
