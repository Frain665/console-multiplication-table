from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from scraper.core.models import Request
from scraper.core.spider import Spider, SpiderResponse
from scraper.parsers.html_parser import HTMLParser


class NewsSpider(Spider):
    name = "news"
    allowed_domains = []
    start_urls = []

    custom_settings = {
        "max_depth": 3,
        "respect_robots_txt": True,
    }

    def __init__(self, sources: list[str] | None = None, **kwargs):
        super().__init__(**kwargs)
        self._sources = sources or []
        if self._sources:
            self.start_urls = self._sources

    async def parse(self, response: SpiderResponse) -> AsyncGenerator[Any, None]:
        parser = HTMLParser(response.data)

        title = None
        for sel in ["h1", "h1.article-title", ".entry-title h1", "title"]:
            el = parser.select_one(sel)
            if el:
                title = el.get_text(strip=True)
                break

        text = None
        for sel in ["article", ".article-content", ".post-content", ".entry-content", "main"]:
            el = parser.select_one(sel)
            if el:
                text = el.get_text(strip=True)[:5000]
                break

        pub_date = None
        for sel in ["time", ".date", ".published", ".post-date"]:
            el = parser.select_one(sel)
            if el:
                pub_date = el.get_text(strip=True)
                break
            time_el = parser.select_one(f"{sel}[datetime]")
            if time_el:
                pub_date = time_el.get_attr("datetime")

        meta = parser.extract_meta()

        yield {
            "url": response.url,
            "title": title or meta.get("title", ""),
            "text": text or "",
            "description": meta.get("description", ""),
            "keywords": meta.get("keywords", ""),
            "author": meta.get("author", ""),
            "published_date": pub_date,
            "source_domain": __import__("urllib.parse").urlparse(response.url).netloc,
        }

    async def start_requests(self) -> AsyncGenerator[Request, None]:
        for url in self.start_urls:
            yield Request(url=url, metadata={"source": "news"})
