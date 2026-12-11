"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed environment-driven application settings."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="OpsPilot")
    app_version: str = Field(default="0.1.0")
    app_env: str = Field(default="development")
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")
    api_v1_prefix: str = Field(default="/api/v1")

    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    database_url: str = Field(
        default="postgresql+psycopg://opspilot:change_me_local_dev@localhost:5432/opspilot"
    )
    readonly_database_url: str = Field(
        default="postgresql+psycopg://opspilot_readonly:change_me_readonly@localhost:5432/opspilot"
    )

    jwt_secret_key: str = Field(default="dev_only_replace_with_32_plus_char_secret_key")
    jwt_algorithm: str = Field(default="HS256")
    access_token_expire_minutes: int = Field(default=30)
    refresh_token_expire_days: int = Field(default=7)

    storage_dir: str = Field(default="./storage")
    max_upload_size_mb: int = Field(default=20)

    llm_provider: str = Field(default="auto")
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_model: str = Field(default="llama3.2")
    gemini_api_key: str = Field(default="")
    hosted_llm_api_key: str = Field(default="")
    hosted_llm_model: str = Field(default="gemini-2.5-flash")

    @property
    def effective_gemini_api_key(self) -> str:
        """Return Gemini API key from either GEMINI_API_KEY or HOSTED_LLM_API_KEY."""
        return (self.gemini_api_key or self.hosted_llm_api_key).strip()

    embedding_provider: str = Field(default="local_hash")
    embedding_model: str = Field(default="all-MiniLM-L6-v2")
    embedding_dim: int = Field(default=384)
    chunk_size: int = Field(default=600)
    chunk_overlap: int = Field(default=100)
    rate_limit_per_minute: int = Field(default=120)

    @property
    def cors_origins_list(self) -> list[str]:
        """Split comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
