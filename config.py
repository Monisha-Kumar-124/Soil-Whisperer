"""Application configuration classes for Soil Whisperer."""

from __future__ import annotations

import os
import secrets
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)


def _normalize_db_uri(raw_uri: str | None) -> str:
    if not raw_uri:
        return f"sqlite:///{(INSTANCE_DIR / 'soil_whisperer.db').as_posix()}"
    if raw_uri.startswith("sqlite:///") and not raw_uri.startswith("sqlite:////"):
        rel_path = raw_uri.replace("sqlite:///", "", 1)
        abs_path = (BASE_DIR / rel_path).resolve()
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{abs_path.as_posix()}"
    return raw_uri


class BaseConfig:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-in-production-soil-whisperer")
    SQLALCHEMY_DATABASE_URI = _normalize_db_uri(os.environ.get("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    AUTO_SEED_DEMO = os.environ.get("AUTO_SEED_DEMO", "false").lower() == "true"

    # Session & Cookie Security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_DURATION = timedelta(days=14)
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)

    # CSRF protection
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600

    # Paths
    BASE_DIR = BASE_DIR
    DATASETS_DIR = BASE_DIR / "datasets"
    CROP_CATALOG_PATH = BASE_DIR / "datasets" / "crop_catalog.json"
    SAVED_MODELS_DIR = BASE_DIR / "app" / "ml" / "saved_models"

    # Weather API settings (keys strictly server-side via environment variables)
    WEATHER_PROVIDER = os.environ.get("WEATHER_PROVIDER", "open-meteo").lower().strip()
    OPENWEATHER_API_KEY = os.environ.get("OPENWEATHER_API_KEY", "").strip()
    WEATHERAPI_KEY = os.environ.get("WEATHERAPI_KEY", "").strip()
    ENABLE_OPEN_METEO_FALLBACK = os.environ.get("ENABLE_OPEN_METEO_FALLBACK", "true").lower() == "true"
    WEATHER_CACHE_TTL_SECONDS = int(os.environ.get("WEATHER_CACHE_TTL_SECONDS", "900"))
    WEATHER_HTTP_TIMEOUT = 6


class DevelopmentConfig(BaseConfig):
    DEBUG = True


class TestingConfig(BaseConfig):
    TESTING = True
    DEBUG = False
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WEATHER_CACHE_TTL_SECONDS = 60
    ENABLE_OPEN_METEO_FALLBACK = False
    AUTO_SEED_DEMO = False


class ProductionConfig(BaseConfig):
    DEBUG = False
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "true").lower() == "true"

    @classmethod
    def validate(cls) -> None:
        env_secret = os.environ.get("SECRET_KEY", "").strip()
        allow_ephemeral = os.environ.get("ALLOW_EPHEMERAL_SECRET", "false").lower() == "true"
        if not env_secret or env_secret == "dev-only-change-in-production-soil-whisperer":
            if allow_ephemeral:
                cls.SECRET_KEY = secrets.token_hex(32)
                return
            raise RuntimeError(
                "SECRET_KEY environment variable must be set to a strong random value in production."
            )
        cls.SECRET_KEY = env_secret


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
