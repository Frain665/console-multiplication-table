"""
Общие фикстуры для тестов.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio

from scraper.core.engine import Engine, EngineBackend
from scraper.core.throttler import Throttler
from scraper.middleware.cache import CacheMiddleware
from scraper.middleware.proxy import ProxyRotator
from scraper.middleware.useragent import UserAgentRotator


@pytest.fixture
def sample_html() -> str:
    return """<!DOCTYPE html>
<html>
<head><title>Test Page</title></head>
<body>
    <h1 id="title">Hello World</h1>
    <p class="content">This is a test paragraph.</p>
    <a href="https://example.com/page2">Link 2</a>
    <a href="/relative">Relative Link</a>
    <img src="image.jpg" alt="Test Image">
    <table>
        <tr><td>A</td><td>B</td></tr>
        <tr><td>C</td><td>D</td></tr>
    </table>
</body>
</html>"""


@pytest.fixture
def sample_json() -> str:
    return '{"users": [{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}], "total": 2}'


@pytest_asyncio.fixture
async def engine() -> AsyncGenerator[Engine, None]:
    engine = Engine(
        backend=EngineBackend.HTTPX,
        concurrency=5,
        retry_on_failure=False,
    )
    yield engine
    await engine.close()


@pytest.fixture
def throttler() -> Throttler:
    return Throttler(enabled=False)


@pytest.fixture
def proxy_rotator() -> ProxyRotator:
    return ProxyRotator(enabled=False)


@pytest.fixture
def user_agent_rotator() -> UserAgentRotator:
    return UserAgentRotator(enabled=True)


@pytest.fixture
def cache() -> CacheMiddleware:
    return CacheMiddleware(enabled=False)
