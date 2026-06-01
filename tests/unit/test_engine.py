"""
Тесты движка.
"""

from __future__ import annotations

import httpx
import pytest
import respx

from scraper.core.engine import Engine, EngineBackend, Request, Response


@pytest.mark.asyncio
async def test_engine_initialization():
    engine = Engine(backend=EngineBackend.HTTPX, concurrency=5)
    assert engine.backend == EngineBackend.HTTPX
    assert not engine._closed
    await engine.close()
    assert engine._closed


@pytest.mark.asyncio
async def test_engine_close_idempotent():
    engine = Engine()
    await engine.close()
    await engine.close()
    assert engine._closed


@pytest.mark.asyncio
async def test_engine_fetch_httpx():
    engine = Engine(
        backend=EngineBackend.HTTPX,
        retry_on_failure=False,
    )

    with respx.mock:
        route = respx.get("https://example.com").mock(
            return_value=httpx.Response(200, text="Hello World")
        )
        request = Request(url="https://example.com")
        response = await engine.fetch(request)

        assert response.status_code == 200
        assert response.text == "Hello World"
        assert route.called

    await engine.close()


@pytest.mark.asyncio
async def test_engine_fetch_with_redirect():
    engine = Engine(
        backend=EngineBackend.HTTPX,
        follow_redirects=True,
        retry_on_failure=False,
    )

    with respx.mock:
        respx.get("https://example.com/redirect").mock(
            return_value=httpx.Response(302, headers={"location": "https://example.com/target"})
        )
        respx.get("https://example.com/target").mock(
            return_value=httpx.Response(200, text="Target")
        )

        request = Request(url="https://example.com/redirect")
        response = await engine.fetch(request)

        assert response.url == "https://example.com/target"
        assert response.text == "Target"

    await engine.close()


@pytest.mark.asyncio
async def test_engine_fetch_with_headers():
    engine = Engine(retry_on_failure=False)
    with respx.mock:
        def check_headers(request: httpx.Request):
            assert request.headers["user-agent"] == "TestAgent/1.0"
            return httpx.Response(200, text="ok")

        respx.get("https://example.com").mock(side_effect=check_headers)

        request = Request(url="https://example.com", headers={"user-agent": "TestAgent/1.0"})
        response = await engine.fetch(request)
        assert response.status_code == 200

    await engine.close()


@pytest.mark.asyncio
async def test_engine_fetch_error():
    engine = Engine(retry_on_failure=False)
    with respx.mock:
        respx.get("https://example.com/error").mock(
            return_value=httpx.Response(500)
        )
        request = Request(url="https://example.com/error")
        response = await engine.fetch(request)
        assert response.status_code == 500

    await engine.close()


@pytest.mark.asyncio
async def test_engine_closed_error():
    engine = Engine()
    await engine.close()
    with pytest.raises(RuntimeError, match="Engine is closed"):
        await engine.fetch(Request(url="https://example.com"))


def test_response_properties():
    response = Response(
        url="https://example.com",
        status_code=200,
        headers={"content-type": "text/html"},
        text="<html></html>",
        content=b"<html></html>",
        elapsed=0.1,
    )
    assert response.ok is True
    assert response.status_code == 200

    response.status_code = 404
    assert response.ok is False


def test_response_json():
    response = Response(
        url="https://example.com/api",
        status_code=200,
        headers={"content-type": "application/json"},
        text='{"key": "value"}',
        content=b'{"key": "value"}',
        elapsed=0.1,
    )
    assert response.json() == {"key": "value"}


@pytest.mark.asyncio
async def test_request_dataclass():
    request = Request(
        url="https://example.com",
        method="POST",
        headers={"X-Custom": "test"},
        json_data={"key": "value"},
        timeout=10.0,
        priority=1,
    )
    assert request.url == "https://example.com"
    assert request.method == "POST"
    assert request.json_data == {"key": "value"}
    assert request.priority == 1
