"""
Тесты middleware.
"""

from __future__ import annotations

import pytest

from scraper.middleware.proxy import ProxyRotator, Proxy
from scraper.middleware.useragent import UserAgentRotator
from scraper.middleware.cache import CacheMiddleware


class TestProxyRotator:
    def test_initialization(self):
        rotator = ProxyRotator(enabled=False)
        assert rotator.enabled is False

    def test_add_proxy(self):
        rotator = ProxyRotator(enabled=True)
        rotator.add_proxy("http://proxy1:8080")
        rotator.add_proxy("http://proxy2:8080", weight=2)
        assert len(rotator._proxies) == 2

    @pytest.mark.asyncio
    async def test_get_proxy_disabled(self):
        rotator = ProxyRotator(enabled=False)
        result = await rotator.get_proxy()
        assert result is None

    @pytest.mark.asyncio
    async def test_get_proxy_enabled(self):
        rotator = ProxyRotator(enabled=True)
        rotator.add_proxy("http://proxy1:8080")
        result = await rotator.get_proxy()
        assert result == "http://proxy1:8080"

    @pytest.mark.asyncio
    async def test_mark_failed(self):
        rotator = ProxyRotator(enabled=True, max_failures=2)
        rotator.add_proxy("http://proxy1:8080")
        await rotator.mark_failed("http://proxy1:8080")
        assert rotator._proxies[0].failures == 1
        assert rotator._proxies[0].is_working is True
        await rotator.mark_failed("http://proxy1:8080")
        assert rotator._proxies[0].is_working is False

    @pytest.mark.asyncio
    async def test_round_robin(self):
        rotator = ProxyRotator(enabled=True, rotation="round_robin")
        rotator.add_proxy("http://p1:8080")
        rotator.add_proxy("http://p2:8080")

        first = await rotator.get_proxy()
        second = await rotator.get_proxy()
        third = await rotator.get_proxy()

        assert first == "http://p1:8080"
        assert second == "http://p2:8080"
        assert third == "http://p1:8080"


class TestUserAgentRotator:
    def test_initialization(self):
        rotator = UserAgentRotator(enabled=True)
        assert rotator.enabled is True

    def test_get_random(self):
        rotator = UserAgentRotator(enabled=True, mode="random")
        ua = rotator.get()
        assert isinstance(ua, str)
        assert "Mozilla" in ua

    def test_get_round_robin(self):
        agents = ["UA1", "UA2", "UA3"]
        rotator = UserAgentRotator(enabled=True, mode="round_robin", user_agents=agents)
        assert rotator.get() == "UA1"
        assert rotator.get() == "UA2"
        assert rotator.get() == "UA3"
        assert rotator.get() == "UA1"

    def test_disabled_returns_default(self):
        rotator = UserAgentRotator(enabled=False)
        ua = rotator.get()
        assert "Chrome" in ua

    def test_add_agent(self):
        rotator = UserAgentRotator(enabled=True, user_agents=["UA1"])
        rotator.add("UA2")
        assert len(rotator._agents) == 2


class TestCache:
    @pytest.mark.asyncio
    async def test_cache_miss(self):
        cache = CacheMiddleware(enabled=True, backend="memory")
        result = await cache.get("https://example.com")
        assert result is None

    @pytest.mark.asyncio
    async def test_cache_hit(self):
        cache = CacheMiddleware(enabled=True, backend="memory", ttl=60)
        await cache.set("https://example.com", {"data": "test"})
        result = await cache.get("https://example.com")
        assert result == {"data": "test"}

    @pytest.mark.asyncio
    async def test_cache_invalidate(self):
        cache = CacheMiddleware(enabled=True, backend="memory")
        await cache.set("https://example.com", {"data": "test"})
        await cache.invalidate("https://example.com")
        result = await cache.get("https://example.com")
        assert result is None

    @pytest.mark.asyncio
    async def test_cache_clear(self):
        cache = CacheMiddleware(enabled=True, backend="memory")
        await cache.set("https://example.com/a", {"data": "a"})
        await cache.set("https://example.com/b", {"data": "b"})
        await cache.clear()
        assert await cache.size() == 0
        assert cache.hit_rate == 0.0

    def test_cache_disabled(self):
        cache = CacheMiddleware(enabled=False)
        assert cache.enabled is False

    def test_normalize_url_strips_params(self):
        cache = CacheMiddleware(
            enabled=True,
            ignore_params=["utm_source", "fbclid"],
        )
        url = "https://example.com/page?utm_source=google&a=1&fbclid=abc"
        normalized = cache._normalize_url(url)
        assert "utm_source" not in normalized
        assert "fbclid" not in normalized
        assert "a=1" in normalized
