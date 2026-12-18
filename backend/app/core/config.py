from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import SecretStr, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    gemini_api_key: SecretStr | None = Field(None, repr=False)
    gemini_model: Literal["gemini-3.5-flash-lite"] = "gemini-3.5-flash-lite"
    menu_ai_import_enabled: bool = True
    menu_ai_max_image_size_mb: int = Field(5, ge=1, le=10)
    menu_ai_max_images: int = Field(3, ge=1, le=5)
    menu_ai_per_minute: int = Field(4, ge=1, le=30)
    chatbot_enabled: bool = True
    chatbot_fallback_enabled: bool = True
    chatbot_per_minute: int = Field(20, ge=1, le=200)
    chatbot_daily_limit: int = Field(30, ge=0, le=10000)
    app_name: str = "Trayline"
    app_env: Literal["production", "development", "test"] = "development"
    database_url: str = "sqlite:///./canteen.db"
    frontend_origin: str = "http://localhost:5173"
    google_client_id: str = ""
    allowed_student_email_domains: str = ""
    app_timezone: str = "Asia/Kolkata"
    upi_payee_address: str = Field(
        default="", pattern=r"^(?:[a-zA-Z0-9._-]+@[a-zA-Z0-9._-]+)?$", max_length=255
    )
    upi_payee_name: str = Field(default="", max_length=120)
    payment_mode: Literal["manual", "simulation"] = "manual"
    log_level: str = "INFO"
    document_storage_path: str = "./private/achievements"
    max_document_size_mb: int = Field(default=5, ge=1, le=5)
    max_attachments: int = Field(default=3, ge=1, le=5)
    enable_background_scheduler: bool = True
    scheduler_interval_seconds: int = Field(default=30, ge=1, le=600)
    session_secret: str = ""
    session_hours: int = Field(default=12, ge=1, le=72)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("google_client_id")
    @classmethod
    def normalize_google_id(cls, value: str) -> str:
        value = value.strip()
        return "" if value.startswith("your_") else value

    @property
    def origins(self):
        return [x.strip().rstrip("/") for x in self.frontend_origin.split(",")]

    @property
    def production(self):
        return self.app_env == "production"

    @model_validator(mode="after")
    def validate_config(self):
        ZoneInfo(self.app_timezone)
        if self.payment_mode == "simulation" and self.app_env != "test":
            raise ValueError("Simulated UPI is restricted to tests")
        if self.production and (
            not self.google_client_id or self.google_client_id.startswith("your_")
        ):
            raise ValueError("Configure GOOGLE_CLIENT_ID")
        if self.production and (
            len(self.session_secret) < 32
            or not all(x.startswith("https://") for x in self.origins)
        ):
            raise ValueError(
                "Configure SESSION_SECRET and exact HTTPS frontend origins"
            )
        return self


@lru_cache
def get_settings():
    return Settings()
