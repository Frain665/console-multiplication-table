"""
Движок скрапера — абстракция над httpx и Playwright.
Автоматический выбор бэкенда, HTTP/2, semaphore для контроля конкурентности.
"""

from __future__ import annotations

import asyncio
import enum
from dataclasses import dataclass, field
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from loguru import logger

from scraper.core.retry import RetryHandler
from scraper.core.throttler import Throttler
from scraper.middleware.useragent import UserAgentRotator
from scraper.middleware.proxy import ProxyRotator


class EngineBackend(str, enum.Enum):
    HTTPX = "httpx"
    PLAYWRIGHT = "playwright"
    AUTO = "auto"


@dataclass
class Request:
    url: str
    method: str = "GET"
    headers: dict[str, str] = field(default_factory=dict)
    params: dict[str, str] = field(default_factory=dict)
    data: Optional[dict[str, Any]] = None
    json_data: Optional[dict[str, Any]] = None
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


class Engine:
    def __init__(
        self,
        backend: EngineBackend | str = EngineBackend.HTTPX,
        concurrency: int = 10,
        timeout: float = 30.0,
        http2: bool = True,
        verify_ssl: bool = True,
        follow_redirects: bool = True,
        max_redirects: int = 5,
        retry_on_failure: bool = True,
        max_retries: int = 3,
        retry_backoff: float = 1.0,
        retry_backoff_max: float = 60.0,
        semaphore_size: int = 20,
        proxy_rotator: Optional[ProxyRotator] = None,
        user_agent_rotator: Optional[UserAgentRotator] = None,
        throttler: Optional[Throttler] = None,
        retry_handler: Optional[RetryHandler] = None,
    ):
        self.backend = EngineBackend(backend)
        self.timeout = timeout
        self.http2 = http2
        self.verify_ssl = verify_ssl
        self.follow_redirects = follow_redirects
        self.max_redirects = max_redirects
        self.retry_on_failure = retry_on_failure

        self._semaphore = asyncio.Semaphore(semaphore_size)
        self._client: Optional[httpx.AsyncClient] = None
        self._playwright_context: Optional[Any] = None
        self._playwright_browser: Optional[Any] = None
        self._closed = False

        self.proxy_rotator = proxy_rotator or ProxyRotator()
        self.user_agent_rotator = user_agent_rotator or UserAgentRotator()
        self.throttler = throttler or Throttler()
        self.retry_handler = retry_handler or RetryHandler(
            max_retries=max_retries if retry_on_failure else 0,
            base_delay=retry_backoff,
            max_delay=retry_backoff_max,
        )

        logger.info(
            "Engine initialized",
            backend=self.backend.value,
            concurrency=concurrency,
            http2=http2,
        )

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            limits = httpx.Limits(
                max_keepalive_connections=20,
                max_connections=100,
            )
            proxies = None
            if self.proxy_rotator and self.proxy_rotator.enabled:
                proxy_url = await self.proxy_rotator.get_proxy()
                if proxy_url:
                    proxies = str(proxy_url)

            timeout_config = httpx.Timeout(self.timeout)
            self._client = httpx.AsyncClient(
                http2=self.http2,
                verify=self.verify_ssl,
                follow_redirects=self.follow_redirects,
                timeout=timeout_config,
                limits=limits,
                proxies=proxies,
            )
        return self._client

    async def _get_playwright_page(self):
        if self._playwright_context is None:
            from playwright.async_api import async_playwright

            self._playwright_instance = await async_playwright().start()
            self._playwright_browser = await self._playwright_instance.chromium.launch(
                headless=True,
            )
            self._playwright_context = await self._playwright_browser.new_context(
                viewport={"width": 1920, "height": 1080},
                user_agent=self.user_agent_rotator.get(),
            )
        page = await self._playwright_context.new_page()
        return page

    async def fetch(self, request: Request) -> Response:
        if self._closed:
            raise RuntimeError("Engine is closed")

        use_playwright = request.use_playwright or self.backend == EngineBackend.PLAYWRIGHT
        if self.backend == EngineBackend.AUTO:
            use_playwright = await self._detect_dynamic(request.url)

        await self.throttler.acquire(request.url)

        if use_playwright:
            return await self._fetch_playwright(request)
        return await self._fetch_httpx(request)

    async def _fetch_httpx(self, request: Request) -> Response:
        async def _do_fetch() -> Response:
            async with self._semaphore:
                client = await self._get_client()
                headers = {**request.headers}
                if self.user_agent_rotator:
                    headers.setdefault("user-agent", self.user_agent_rotator.get())

                start = asyncio.get_event_loop().time()
                response = await client.request(
                    method=request.method,
                    url=request.url,
                    params=request.params,
                    data=request.data,
                    json=request.json_data,
                    headers=headers,
                    cookies=request.cookies,
                    follow_redirects=request.follow_redirects,
                )
                elapsed = asyncio.get_event_loop().time() - start

                content = response.content
                text = response.text

                return Response(
                    url=str(response.url),
                    status_code=response.status_code,
                    headers=dict(response.headers),
                    text=text,
                    content=content,
                    elapsed=elapsed,
                    encoding=response.encoding or "utf-8",
                    history=[
                        {"url": str(r.url), "status_code": r.status_code}
                        for r in response.history
                    ],
                    backend="httpx",
                )

        if self.retry_on_failure:
            return await self.retry_handler.execute_with_retry(_do_fetch)
        return await _do_fetch()

    async def _fetch_playwright(self, request: Request) -> Response:
        async def _do_fetch() -> Response:
            async with self._semaphore:
                page = await self._get_playwright_page()
                try:
                    headers = {k.lower(): v for k, v in request.headers.items()}
                    if "user-agent" not in headers and self.user_agent_rotator:
                        await page.set_extra_http_headers(
                            {"User-Agent": self.user_agent_rotator.get()}
                        )

                    start = asyncio.get_event_loop().time()

                    if request.json_data:
                        await page.set_extra_http_headers({
                            "Content-Type": "application/json",
                        })

                    response = await page.goto(
                        request.url,
                        wait_until="networkidle",
                        timeout=int(request.timeout * 1000),
                    )

                    if response is None:
                        raise RuntimeError(f"No response from {request.url}")

                    content = await page.content()
                    elapsed = asyncio.get_event_loop().time() - start

                    return Response(
                        url=page.url,
                        status_code=response.status,
                        headers=dict(response.headers),
                        text=content,
                        content=content.encode("utf-8"),
                        elapsed=elapsed,
                        backend="playwright",
                    )
                finally:
                    await page.close()

        if self.retry_on_failure:
            return await self.retry_handler.execute_with_retry(_do_fetch)
        return await _do_fetch()

    async def _detect_dynamic(self, url: str) -> bool:
        try:
            client = await self._get_client()
            resp = await client.head(url, follow_redirects=True, timeout=10)
            content_type = resp.headers.get("content-type", "")
            if "javascript" in content_type or resp.status_code in (403, 503):
                return True
            return False
        except Exception:
            return False

    async def close(self):
        if self._closed:
            return
        self._closed = True
        if self._client and not self._client.is_closed:
            await self._client.aclose()
        if self._playwright_context:
            await self._playwright_context.close()
        if self._playwright_browser:
            await self._playwright_browser.close()
        if hasattr(self, "_playwright_instance"):
            await self._playwright_instance.stop()
        logger.info("Engine closed")

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()
