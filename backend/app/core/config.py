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
    # Live multi-speaker STT for sales coach overlay
    deepgram_api_key: str = ""
    deepgram_model: str = "nova-2"
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = "21m00Tcm4TlvDq8ikWAM"
    slack_signing_secret: str = ""
    slack_bot_token: str = ""
    token_encryption_key: str = "0123456789abcdef0123456789abcdef"
    run_workers: str = "true"

    # Meeting bots (W1)
    bot_manager_enabled: str = "true"
    bot_joiner_enabled: str = "true"
    bot_joiner_mode: str = "simulated"  # simulated | recall | zoom | meet | auto
    zoom_account_id: str = ""
    zoom_client_id: str = ""
    zoom_client_secret: str = ""
    zoom_webhook_secret: str = ""
    recall_api_key: str = ""
    recall_webhook_secret: str = ""
    recall_region: str = "us-west-2"
    bot_storage_s3_bucket: str = ""
    bot_storage_s3_region: str = ""

    # Post-meeting email via Gmail (no SendGrid/SES/SMS)
    email_enabled: str = "true"
    # Prefer Gmail API with connected Google OAuth (gmail.send).
    # Fallback mailbox: Gmail address + App Password from Google Account settings.
    gmail_sender_email: str = ""
    gmail_app_password: str = ""
    # Optional dedicated sender refresh token (Gmail API as a system mailbox)
    gmail_refresh_token: str = ""
    post_meeting_email_attendees: str = "true"

  # Email verification for password signups (OAuth users auto-verified)
    require_email_verification: str = "true"
    email_verification_ttl_hours: int = 48

    rate_limit_per_minute: int = 120
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""

    def recall_configured(self) -> bool:
        return bool(self.recall_api_key)

    def email_on(self) -> bool:
        return self.email_enabled.lower() != "false"

    def gmail_smtp_configured(self) -> bool:
        return bool(self.gmail_sender_email and self.gmail_app_password)

    def gmail_api_mailbox_configured(self) -> bool:
        return bool(
            self.gmail_refresh_token
            and self.google_client_id
            and self.google_client_secret
        )

    def effective_bot_joiner_mode(self) -> str:
        """Resolve joiner mode; `auto` prefers Recall when configured."""
        mode = (self.bot_joiner_mode or "simulated").lower().strip()
        if mode == "auto":
            return "recall" if self.recall_configured() else "simulated"
        return mode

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

    def deepgram_configured(self) -> bool:
        return bool(self.deepgram_api_key)

    def email_verification_required(self) -> bool:
        return self.require_email_verification.lower() != "false"

    # Bot joiner tuning (Recall)
    bot_waiting_room_timeout_sec: int = 1200
    bot_reconnect_max_attempts: int = 3
    bot_reconnect_delay_sec: int = 20

    def elevenlabs_configured(self) -> bool:
        return bool(self.elevenlabs_api_key)

    def slack_configured(self) -> bool:
        return bool(self.slack_signing_secret and self.slack_bot_token)

    def bots_manager_on(self) -> bool:
        return self.bot_manager_enabled.lower() != "false"

    def bots_joiner_on(self) -> bool:
        return self.bot_joiner_enabled.lower() != "false"


settings = Settings()
