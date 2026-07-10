from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = ""
    redis_url: str = "redis://localhost:6381"
    api_port: int = 3001
    api_url: str = "http://localhost:3001"
    web_url: str = "http://localhost:5173"
    node_env: str = "development"
    jwt_secret: str = "dev-secret-change-me"
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:3001/api/v1/auth/google/callback"
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    microsoft_redirect_uri: str = (
        "http://localhost:3001/api/v1/auth/microsoft/callback"
    )
    microsoft_tenant: str = "common"
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = "21m00Tcm4TlvDq8ikWAM"
    slack_signing_secret: str = ""
    slack_bot_token: str = ""
    token_encryption_key: str = "0123456789abcdef0123456789abcdef"
    run_workers: str = "true"

    @property
    def is_production(self) -> bool:
        return self.node_env.lower() == "production"

    @property
    def workers_enabled(self) -> bool:
        return self.run_workers.lower() != "false"

    @property
    def async_database_url(self) -> str:
        url = self.database_url
        if not url:
            return url
        # Strip Prisma-style query params; use asyncpg
        if "?" in url:
            url = url.split("?", 1)[0]
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        return url

    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    def microsoft_configured(self) -> bool:
        return bool(self.microsoft_client_id and self.microsoft_client_secret)

    def anthropic_configured(self) -> bool:
        return bool(self.anthropic_api_key)

    def openai_configured(self) -> bool:
        return bool(self.openai_api_key)

    def elevenlabs_configured(self) -> bool:
        return bool(self.elevenlabs_api_key)

    def slack_configured(self) -> bool:
        return bool(self.slack_signing_secret and self.slack_bot_token)


settings = Settings()
