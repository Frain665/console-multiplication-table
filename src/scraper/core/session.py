"""
Управление сессиями и cookies.
Поддержка множественных сессий, импорт/экспорт cookies.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from scraper.utils.logger import logger


class SessionManager:
    def __init__(self, storage_dir: Optional[Path] = None):
        self._cookies: dict[str, list[dict[str, Any]]] = {}
        self._headers: dict[str, dict[str, str]] = {}
        self._storage_dir = storage_dir or Path(".session")
        self._storage_dir.mkdir(parents=True, exist_ok=True)

    def set_cookies(self, domain: str, cookies: list[dict[str, Any]]):
        self._cookies[domain] = cookies

    def get_cookies(self, domain: str) -> list[dict[str, Any]]:
        return self._cookies.get(domain, [])

    def set_header(self, domain: str, key: str, value: str):
        if domain not in self._headers:
            self._headers[domain] = {}
        self._headers[domain][key] = value

    def get_headers(self, domain: str) -> dict[str, str]:
        return {**self._headers.get(domain, {})}

    def update_from_response(self, domain: str, response_headers: dict[str, str]):
        set_cookie = response_headers.get("set-cookie")
        if set_cookie:
            cookies = self._parse_set_cookie(set_cookie)
            existing = self._cookies.get(domain, [])
            existing.extend(cookies)
            self._cookies[domain] = existing

    def save(self, name: str = "default"):
        path = self._storage_dir / f"{name}.json"
        data = {
            "cookies": self._cookies,
            "headers": self._headers,
        }
        path.write_text(json.dumps(data, indent=2, default=str))
        logger.debug(f"Session saved to {path}")

    def load(self, name: str = "default") -> bool:
        path = self._storage_dir / f"{name}.json"
        if not path.exists():
            return False
        data = json.loads(path.read_text())
        self._cookies = data.get("cookies", {})
        self._headers = data.get("headers", {})
        logger.debug(f"Session loaded from {path}")
        return True

    def clear(self):
        self._cookies.clear()
        self._headers.clear()

    @staticmethod
    def _parse_set_cookie(header: str) -> list[dict[str, Any]]:
        cookies = []
        for part in header.split(","):
            part = part.strip()
            if "=" in part:
                name, rest = part.split("=", 1)
                value = rest.split(";")[0]
                cookies.append({"name": name.strip(), "value": value})
        return cookies
