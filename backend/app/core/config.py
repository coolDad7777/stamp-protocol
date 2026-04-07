from pydantic_settings import BaseSettings
from functools import lru_cache
import secrets
import os


class Settings(BaseSettings):
    """Application settings."""
    
    API_V1_PREFIX: str = "/api/v1"
    PROJECT_NAME: str = "STAMP Protocol"
    VERSION: str = "1.0.0"
    
    SECRET_KEY: str = os.getenv("SECRET_KEY", secrets.token_urlsafe(32))
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    
    JWT_PRIVATE_KEY: str = os.getenv("JWT_PRIVATE_KEY", secrets.token_hex(32))
    JWT_PUBLIC_KEY: str = os.getenv("JWT_PUBLIC_KEY", secrets.token_hex(32))
    
    STAMP_PRIVATE_KEY: bytes = bytes.fromhex(os.getenv("STAMP_PRIVATE_KEY", secrets.token_hex(32)))
    STAMP_PUBLIC_KEY: bytes = bytes.fromhex(os.getenv("STAMP_PUBLIC_KEY", secrets.token_hex(32)))
    
    DATABASE_URL: str = os.getenv("DATABASE_URL", "postgresql://stamp_user:password@localhost:5432/stamp_db")
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    
    DEFAULT_GEOHASH_PRECISION: int = 7
    RATE_LIMIT_CHECKINS_PER_HOUR: int = 10
    DEFAULT_DATA_RETENTION_DAYS: int = 90
    
    ALLOWED_ORIGINS: list[str] = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:8081").split(",")

    # Blockchain anchoring (all optional — system works in "local" mode without these)
    ETHEREUM_RPC_URL: str = os.getenv("ETHEREUM_RPC_URL", "")
    ANCHOR_CONTRACT_ADDRESS: str = os.getenv("ANCHOR_CONTRACT_ADDRESS", "")
    ANCHOR_PRIVATE_KEY: str = os.getenv("ANCHOR_PRIVATE_KEY", "")
    ANCHOR_NETWORK: str = os.getenv("ANCHOR_NETWORK", "local")
    
    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
