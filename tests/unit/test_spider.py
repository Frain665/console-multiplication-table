"""
Тесты базового паука.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest

from scraper.core.spider import Spider, SpiderResponse


class TestSpider(Spider):
    name = "test"
    start_urls = ["https://example.com"]
    allowed_domains = ["example.com"]

    async def parse(self, response: SpiderResponse) -> AsyncGenerator[dict, None]:
        yield {"url": response.url, "status": response.status}


@pytest.mark.asyncio
async def test_spider_initialization():
    spider = TestSpider()
    assert spider.name == "test"
    assert spider.start_urls == ["https://example.com"]
    assert spider.allowed_domains == ["example.com"]
    assert spider.stats == {"requests": 0, "responses": 0, "errors": 0, "items": 0}


def test_spider_should_follow():
    spider = TestSpider()
    assert spider.should_follow("https://example.com/page") is True
    assert spider.should_follow("https://other.com/page") is False


@pytest.mark.asyncio
async def test_spider_start_requests():
    spider = TestSpider()
    requests = []
    async for req in spider.start_requests():
        requests.append(req)
    assert len(requests) == 1
    assert requests[0].url == "https://example.com"


@pytest.mark.asyncio
async def test_spider_process_item():
    spider = TestSpider()
    result = await spider.process_item({"test": "data"})
    assert result == {"test": "data"}


def test_spider_response_from_engine_response():
    from scraper.core.engine import Response

    engine_response = Response(
        url="https://example.com",
        status_code=200,
        headers={"content-type": "text/html"},
        text="<html></html>",
        content=b"<html></html>",
        elapsed=0.1,
    )

    spider_response = SpiderResponse.from_engine_response(engine_response)
    assert spider_response.url == "https://example.com"
    assert spider_response.status == 200
    assert spider_response.data == "<html></html>"
