from functools import lru_cache
import os

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/twiggy"
    test_database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/twiggy_test"
    cors_origins: str = "http://localhost:3000"
    sim_speed: float = Field(default=1.0, gt=0)
    confirmation_ttl_seconds: int = Field(default=300, ge=1)
    eval_token_enabled: bool = True
    travel_speed_kmh: int = 25
    travel_handoff_minutes: int = 5
    port: int = Field(default=8000, ge=1, le=65535)
    groq_api_key: str | None = Field(default=None, validation_alias="GROQ_API_KEY")
    groq_model: str = "llama-3.3-70b-versatile"
    genie_test_mode: bool = Field(default=False, validation_alias="GENIE_TEST_MODE")
    genie_max_steps: int = Field(default=8, ge=1, le=20)
    genie_rate_limit_per_min: int = Field(default=30, ge=1)
    mcp_internal_url: str = Field(
        default_factory=lambda: f"http://127.0.0.1:{os.getenv('PORT', '8000')}/mcp"
    )

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://"):]
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value[len("postgresql://"):]
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
