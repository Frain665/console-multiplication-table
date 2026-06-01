from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Request:
    url: str
    method: str = "GET"
    headers: dict[str, str] = field(default_factory=dict)
    params: dict[str, str] = field(default_factory=dict)
    data: dict[str, Any] | None = None
    json_data: dict[str, Any] | None = None
    cookies: dict[str, str] = field(default_factory=dict)
    timeout: float = 30.0
    follow_redirects: bool = True
    max_redirects: int = 5
    use_playwright: bool = False
    priority: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Response:
    url: str
    status_code: int
    headers: dict[str, str]
    text: str
    content: bytes
    elapsed: float
    encoding: str = "utf-8"
    history: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    from_cache: bool = False
    backend: str = "httpx"

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 400

    def json(self) -> Any:
        import orjson
        return orjson.loads(self.text)
