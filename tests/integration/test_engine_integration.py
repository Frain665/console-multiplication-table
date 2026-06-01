"""
Интеграционные тесты движка.
"""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
@pytest.mark.network
async def test_engine_real_request():
    """Тест с реальным HTTP запросом (требует сеть)."""
    from scraper.core.engine import Engine, EngineBackend, Request

    engine = Engine(backend=EngineBackend.HTTPX, concurrency=5, retry_on_failure=False)
    try:
        request = Request(url="https://httpbin.org/get", timeout=15.0)
        response = await engine.fetch(request)
        assert response.status_code == 200
        data = response.json()
        assert "url" in data
    finally:
        await engine.close()


@pytest.mark.asyncio
@pytest.mark.network
async def test_engine_with_proxy():
    """Тест с прокси (требует настроенный прокси)."""
    pytest.skip("Proxy test requires configured proxy")


@pytest.mark.asyncio
@pytest.mark.network
async def test_engine_with_user_agent():
    from scraper.core.engine import Engine, Request

    engine = Engine(retry_on_failure=False)
    try:
        request = Request(url="https://httpbin.org/user-agent", timeout=15.0)
        response = await engine.fetch(request)
        assert response.status_code == 200
    finally:
        await engine.close()
