from pydantic_settings import BaseSettings
from typing import List
import os
import sys

try:
    sys.path.insert(0, '/etc/secrets')
    from jwt_secret import JWT_SECRET as HARDCODED_SECRET
except ImportError:
    HARDCODED_SECRET = None


class Settings(BaseSettings):
    # MongoDB
    MONGODB_URL: str
    DATABASE_NAME: str = "social_platform"
    

    ENABLE_MTLS: bool = False
    # mTLS Configuration
    CA_CERT_PATH: str = "/home/ubuntu/backend/capstone-backend/certs/ca-cert.pem"
    MTLS_ENABLED: bool = False

    # JWT
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    GATEWAY_MODE: bool = False  # ← Add this line
    # Cloudinary
    CLOUDINARY_CLOUD_NAME: str
    CLOUDINARY_API_KEY: str
    CLOUDINARY_API_SECRET: str
    ONESIGNAL_APP_ID: str | None = None
    ONESIGNAL_REST_API_KEY: str | None = None
    ONESIGNAL_ENABLED: bool = False
    
    # Gemini
    GEMINI_API_KEY: str
    
    # Redis (Optional)
    REDIS_URL: str = "redis://localhost:6379"
    
    # CORS
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://localhost:19006"
    
    # Environment
    ENVIRONMENT: str = "development"
    
    # Rate Limiting
    RATE_LIMIT_PER_MINUTE: int = 60
    ANON_POST_LIMIT_PER_HOUR: int = 10
    AI_REQUEST_LIMIT_PER_HOUR: int = 20
    JWT_SECRET: str = HARDCODED_SECRET or "fallback-secret"

    # Security
    # Optional Google Safe Browsing API key for URL threat intelligence
    GOOGLE_SAFE_BROWSING_API_KEY: str = ""
    # Secret header required by PATCH /users/{id}/verify (admin-only endpoint)
    ADMIN_SECRET_KEY: str = ""

    

    @property
    def cors_origins(self) -> List[str]:
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",")]
    
    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Settings()
