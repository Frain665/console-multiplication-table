from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from scraper.core.models import Request

from scraper.core.spider import Spider, SpiderResponse
from scraper.parsers.html_parser import HTMLParser


class HabrSpider(Spider):
    name = "habr"
    allowed_domains = ["habr.com"]
    start_urls = ["https://habr.com/ru/articles/"]

    custom_settings = {
        "max_depth": 5,
        "respect_robots_txt": True,
    }

    async def parse(self, response: SpiderResponse) -> AsyncGenerator[Any, None]:
        parser = HTMLParser(response.data)

        articles = parser.select("article.tm-articles-list__item")
        if not articles:
            articles = parser.select("article.post")

        for article in articles:
            title_el = article.select_one("h2 a.tm-title__link")
            if not title_el:
                title_el = article.select_one("h2.post__title a")

            if title_el:
                title = title_el.get_text(strip=True)
                link = title_el.get_href()
                full_url = f"https://habr.com{link}" if link and link.startswith("/") else link

                yield {
                    "title": title,
                    "url": full_url,
                    "source": "habr",
                }

    async def start_requests(self) -> AsyncGenerator[Request, None]:
        for page_num in range(1, 6):
            yield Request(
                url=f"https://habr.com/ru/articles/page{page_num}/",
                metadata={"page": page_num},
            )
