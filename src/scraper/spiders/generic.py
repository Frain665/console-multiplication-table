from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any
from urllib.parse import urljoin, urlparse

from scraper.core.models import Request
from scraper.core.spider import Spider, SpiderResponse
from scraper.parsers.html_parser import HTMLParser


class GenericSpider(Spider):
    name = "generic"
    allowed_domains = []
    start_urls = []

    custom_settings = {
        "max_depth": 2,
        "respect_robots_txt": True,
    }

    def __init__(self, allowed_domains: list[str] | None = None, max_depth: int = 2, **kwargs):
        super().__init__(**kwargs)
        if allowed_domains:
            self.allowed_domains = allowed_domains
        self._max_depth = max_depth
        self._visited: dict[str, int] = {}

    async def parse(self, response: SpiderResponse) -> AsyncGenerator[Any, None]:
        parser = HTMLParser(response.data)

        links = parser.extract_links(base_url=response.url)
        depth = response.metadata.get("depth", 0)

        text = parser.get_text(separator=" ", strip=True)[:10000]
        title_el = parser.select_one("title")
        title = title_el.get_text(strip=True) if title_el else ""

        meta = parser.extract_meta()

        yield {
            "url": response.url,
            "title": title,
            "text": text,
            "description": meta.get("description", ""),
            "links_count": len(links),
            "depth": depth,
            "content_type": response.headers.get("content-type", ""),
        }

        if depth < self._max_depth:
            for link in links:
                abs_url = urljoin(response.url, link)
                parsed = urlparse(abs_url)
                if parsed.scheme not in ("http", "https"):
                    continue
                if self.allowed_domains:
                    if not any(d in parsed.netloc for d in self.allowed_domains):
                        continue
                if abs_url in self._visited:
                    continue
                self._visited[abs_url] = depth + 1
                yield Request(
                    url=abs_url,
                    metadata={"depth": depth + 1},
                )

    async def start_requests(self) -> AsyncGenerator[Request, None]:
        for url in self.start_urls:
            self._visited[url] = 0
            yield Request(url=url, metadata={"depth": 0})
