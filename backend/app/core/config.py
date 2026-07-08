from pydantic_settings import BaseSettings
from functools import lru_cache
from typing import List


class Settings(BaseSettings):
    POSTGRES_DB: str = "habib_metro_db"
    POSTGRES_USER: str = "habib_admin"
    POSTGRES_PASSWORD: str = "HabibMetro2025!"
    DATABASE_URL: str = "postgresql+asyncpg://habib_admin:HabibMetro2025!@db:5432/habib_metro_db"
    SYNC_DATABASE_URL: str = "postgresql://habib_admin:HabibMetro2025!@db:5432/habib_metro_db"
    REDIS_URL: str = "redis://redis:6379"
    JWT_SECRET_KEY: str = "habib-metro-jwt-secret-key-2025-iba-fyp-minimum-32-characters"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    BACKEND_CORS_ORIGINS: List[str] = ["http://localhost:3000"]
    SIMULATION_INTERVAL_SECONDS: int = 30
    GROQ_API_KEY: str = ""
    OPENWEATHER_API_KEY: str = ""
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"

    model_config = {"env_file": ".env", "case_sensitive": True, "extra": "allow"}


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
