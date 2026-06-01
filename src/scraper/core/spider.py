"""
Базовый класс Spider для построения пауков.
Определяет жизненный цикл: start_requests → parse → process_item.
"""

from __future__ import annotations

import abc
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from loguru import logger

from scraper.core.models import Request, Response
from scraper.core.engine import Engine

if TYPE_CHECKING:
    from scraper.middleware.js_render import JSRenderConfig


@dataclass
class SpiderResponse:
    url: str
    status: int
    headers: dict[str, str]
    data: Any
    metadata: dict[str, Any] = field(default_factory=dict)
    from_cache: bool = False

    @classmethod
    def from_engine_response(cls, response: Response) -> SpiderResponse:
        return cls(
            url=response.url,
            status=response.status_code,
            headers=response.headers,
            data=response.text,
            metadata=response.metadata,
            from_cache=response.from_cache,
        )


class Spider(abc.ABC):
    name: str = "base"
    allowed_domains: list[str] = []
    start_urls: list[str] = []
    custom_settings: dict[str, Any] = {}
    js_render_config: JSRenderConfig | None = None

    def __init__(self, engine: Engine | None = None):
        self.engine = engine
        self._seen_urls: set[str] = set()
        self._stats: dict[str, int] = {
            "requests": 0,
            "responses": 0,
            "errors": 0,
            "items": 0,
        }

    @abc.abstractmethod
    async def parse(self, response: SpiderResponse) -> AsyncGenerator[Any, None]:
        yield

    async def start_requests(self) -> AsyncGenerator[Request, None]:
        for url in self.start_urls:
            yield Request(url=url)

    async def process_item(self, item: Any) -> Any:
        return item

    def should_follow(self, url: str) -> bool:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        if self.allowed_domains:
            return any(domain in parsed.netloc for domain in self.allowed_domains)
        return True

    async def crawl(self, engine: Engine) -> AsyncGenerator[Any, None]:
        self.engine = engine
        logger.info(f"Spider '{self.name}' started")

        async for request in self.start_requests():
            if request.url in self._seen_urls:
                continue
            self._seen_urls.add(request.url)

            try:
                response = await engine.fetch(request)
                self._stats["requests"] += 1
                self._stats["responses"] += 1

                spider_response = SpiderResponse.from_engine_response(response)

                async for item in self.parse(spider_response):
                    processed = await self.process_item(item)
                    self._stats["items"] += 1
                    yield processed

            except Exception as e:
                self._stats["errors"] += 1
                logger.error(f"Error crawling {request.url}: {e}")

        logger.info(
            f"Spider '{self.name}' finished",
            stats=self._stats,
        )

    @property
    def stats(self) -> dict[str, int]:
        return {**self._stats}
