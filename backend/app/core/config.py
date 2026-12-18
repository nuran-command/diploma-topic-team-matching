from typing import List

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=True, env_file=".env", extra="ignore")

    PROJECT_NAME: str = "Diploma Topic & Team Matching API"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    SECRET_KEY: SecretStr | None = None
    ENTRA_TENANT_ID: str = ""
    ENTRA_CLIENT_ID: str = ""
    ENTRA_CLIENT_SECRET: SecretStr = SecretStr("")
    ENTRA_REDIRECT_URI: str = ""
    ALLOW_SELF_REGISTRATION: bool = False
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60, ge=1, le=1440)
    JWT_ISSUER: str = "diploma-matching-api"
    JWT_AUDIENCE: str = "diploma-matching-client"
    UNIVERSITY_EMAIL_DOMAINS: list[str] = ["astanait.edu.kz"]
    
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/diploma_matching_db"

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None:
            secret = value.get_secret_value()
            if len(secret.encode("utf-8")) < 32 or secret in {
                "generate_a_random_secure_secret_key_here",
                "diploma-matching-secret-key-change-in-production",
                "diploma-secret-key-change-in-production",
            }:
                raise ValueError("SECRET_KEY must be a generated secret of at least 32 bytes")
        return value

    @field_validator("UNIVERSITY_EMAIL_DOMAINS")
    @classmethod
    def normalize_domains(cls, values: list[str]) -> list[str]:
        domains = sorted({value.strip().lower() for value in values if value.strip()})
        if not domains:
            raise ValueError("At least one university email domain is required")
        return domains


settings = Settings()
