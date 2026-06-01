"""
Загрузка конфигурации из YAML и переменных окружения.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import yaml
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Database
    database_url: str = "sqlite+aiosqlite:///data/scraper.db"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "scraper"
    postgres_user: str = "scraper"
    postgres_password: str = "changeme"

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0

    # Celery
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # Proxy
    proxy_enabled: bool = False
    proxy_list_path: str = "config/proxies.txt"

    # Scraper
    request_delay: float = 1.0
    max_concurrent: int = 10
    respect_robots_txt: bool = True
    user_agent_rotation: bool = True
    cache_enabled: bool = True
    cache_ttl: int = 3600
    stealth_mode: bool = True
    http2_enabled: bool = True

    # CAPTCHA
    captcha_solver: str = "none"
    captcha_api_key: str = ""

    # Logging
    log_level: str = "INFO"
    log_format: str = "json"


def load_config(path: Optional[str] = None) -> dict[str, Any]:
    load_dotenv()

    config: dict[str, Any] = {}

    if path and Path(path).exists():
        with open(path, encoding="utf-8") as f:
            file_config = yaml.safe_load(f)
            if file_config:
                _deep_merge(config, file_config)

    settings = Settings()
    config["settings"] = settings.model_dump()

    return config


def _deep_merge(base: dict[str, Any], update: dict[str, Any]):
    for key, value in update.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
