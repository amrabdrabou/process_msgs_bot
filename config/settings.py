from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    discord_token: str
    # Optional: guild-specific command sync (instant). Omit for global (up to 1 hour).
    discord_guild_id: int | None = None

    database_url: str  # postgresql+asyncpg://user:pass@host/dbname

    # ── LLM provider ──────────────────────────────────────────────────────────
    # Supported values: "anthropic", "openai"
    llm_provider: str = "anthropic"

    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-4-6"

    openai_api_key: str | None = None
    openai_model: str = "gpt-4o"

    # Used only on first run when no channel state exists
    default_message_limit: int = 100


settings = Settings()
