"""
Cloudflare bypass и Stealth-режим для обхода защит.
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from typing import Any

from loguru import logger

from scraper.core.models import Response


@dataclass
class CloudflareResult:
    is_bypassed: bool
    used_method: str
    response_time: float
    response: Response | None = None


class CloudflareBypass:
    def __init__(
        self,
        timeout: float = 30.0,
        max_retries: int = 3,
        verify_ssl: bool = True,
    ):
        self.timeout = timeout
        self.max_retries = max_retries
        self.verify_ssl = verify_ssl

    async def fetch(self, url: str, **kwargs) -> Response:
        timeout = kwargs.get("timeout", self.timeout)
        max_retries = kwargs.get("max_retries", self.max_retries)
        loop = asyncio.get_event_loop()

        for attempt in range(1, max_retries + 1):
            # 1) cloudscraper (sync, run in executor)
            result = await self._try_cloudscraper(url, timeout, loop)
            if result is not None:
                logger.info(f"Cloudflare bypassed via cloudscraper [{url}]")
                return result
            logger.warning(f"cloudscraper failed for {url} (attempt {attempt})")

            # 2) curl_cffi
            result = await self._try_curl_cffi(url, timeout, loop)
            if result is not None:
                logger.info(f"Cloudflare bypassed via curl_cffi [{url}]")
                return result
            logger.warning(f"curl_cffi failed for {url} (attempt {attempt})")

            # 3) undetected-playwright
            result = await self._try_playwright(url, timeout, loop)
            if result is not None:
                logger.info(f"Cloudflare bypassed via undetected-playwright [{url}]")
                return result
            logger.warning(f"undetected-playwright failed for {url} (attempt {attempt})")

            if attempt < max_retries:
                wait = (attempt + 1) * 2.0
                logger.warning(f"Cloudflare bypass retry {attempt}/{max_retries} in {wait:.1f}s")
                await asyncio.sleep(wait)

        raise RuntimeError(f"Failed to bypass Cloudflare for {url} after {max_retries} attempts")

    async def _try_cloudscraper(self, url: str, timeout: float, loop: asyncio.AbstractEventLoop) -> Response | None:
        try:
            import cloudscraper

            scraper = cloudscraper.create_scraper()
            start = loop.time()
            resp = await loop.run_in_executor(
                None,
                lambda: scraper.get(url, timeout=timeout, verify=self.verify_ssl),
            )
            elapsed = loop.time() - start
            text = resp.text

            if self._is_bypassed(resp.status_code, text):
                return self._build_response(
                    url=str(resp.url),
                    status_code=resp.status_code,
                    text=text,
                    headers=dict(resp.headers),
                    elapsed=elapsed,
                    backend="cloudscraper",
                )
            return None
        except Exception as exc:
            logger.debug(f"cloudscraper error: {exc}")
            return None

    async def _try_curl_cffi(self, url: str, timeout: float, loop: asyncio.AbstractEventLoop) -> Response | None:
        try:
            from curl_cffi.requests import AsyncSession

            async with AsyncSession(impersonate="chrome110", verify=self.verify_ssl) as session:
                start = loop.time()
                resp = await session.get(url, timeout=timeout)
                elapsed = loop.time() - start
                text = resp.text

                if self._is_bypassed(resp.status_code, text):
                    return self._build_response(
                        url=str(resp.url),
                        status_code=resp.status_code,
                        text=text,
                        headers=dict(resp.headers),
                        elapsed=elapsed,
                        backend="curl_cffi",
                    )
                return None
        except Exception as exc:
            logger.debug(f"curl_cffi error: {exc}")
            return None

    async def _try_playwright(self, url: str, timeout: float, loop: asyncio.AbstractEventLoop) -> Response | None:
        try:
            from undetected_playwright import async_playwright

            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context(
                    viewport={"width": 1920, "height": 1080},
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36",
                )
                page = await context.new_page()
                stealth = StealthEngine()
                await stealth.apply_stealth(page)

                start = loop.time()
                response = await page.goto(url, wait_until="networkidle", timeout=int(timeout * 1000))
                elapsed = loop.time() - start

                if response is None:
                    return None

                text = await page.content()
                status_code = response.status

                await context.close()
                await browser.close()

                if self._is_bypassed(status_code, text):
                    return self._build_response(
                        url=page.url,
                        status_code=status_code,
                        text=text,
                        headers=dict(response.headers),
                        elapsed=elapsed,
                        backend="undetected-playwright",
                    )
                return None
        except Exception as exc:
            logger.debug(f"undetected_playwright error: {exc}")
            return None

    def _is_bypassed(self, status_code: int, text: str) -> bool:
        if status_code in (403, 503):
            return False
        if status_code >= 400:
            return False
        if "cf-browser-verification" in text:
            return False
        if "Cloudflare" in text and "challenge" in text.lower():
            return False
        return "cf-error" not in text

    @staticmethod
    def _build_response(
        url: str,
        status_code: int,
        text: str,
        headers: dict,
        elapsed: float,
        backend: str,
    ) -> Response:
        return Response(
            url=url,
            status_code=status_code,
            headers={k.lower(): v for k, v in headers.items()},
            text=text,
            content=text.encode("utf-8"),
            elapsed=elapsed,
            backend=backend,
        )


class StealthEngine:
    async def apply_stealth(self, page: Any) -> None:
        patches = [
            self._patch_webdriver,
            self._patch_plugins,
            self._patch_languages,
            self._patch_cdp_webdriver,
            self._patch_hardware_concurrency,
            self._patch_chrome_runtime,
            self._patch_device_memory,
        ]
        for patch in patches:
            try:
                await patch(page)
            except Exception as exc:
                logger.debug(f"Stealth patch {patch.__name__} failed: {exc}")

        logger.debug("Stealth patches applied")

    async def _patch_webdriver(self, page: Any) -> None:
        await page.add_init_script(
            """
            Object.defineProperty(navigator, 'webdriver', {
                get: () => false,
                configurable: true,
            });
            """
        )

    async def _patch_plugins(self, page: Any) -> None:
        await page.add_init_script(
            """
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5],
                configurable: true,
            });
            """
        )

    async def _patch_languages(self, page: Any) -> None:
        await page.add_init_script(
            """
            Object.defineProperty(navigator, 'languages', {
                get: () => ['en-US', 'en'],
                configurable: true,
            });
            """
        )

    async def _patch_cdp_webdriver(self, page: Any) -> None:
        cdp = page.context.browser
        if hasattr(cdp, "on"):
            cdp.on("targetattached", lambda _: None)
        await page.context.add_init_script(
            """
            const newProto = navigator.__proto__;
            delete newProto.webdriver;
            navigator.__proto__ = newProto;
            """
        )

    async def _patch_hardware_concurrency(self, page: Any) -> None:
        cores = random.choice([2, 4, 6, 8])
        await page.add_init_script(
            f"""
            Object.defineProperty(navigator, 'hardwareConcurrency', {{
                get: () => {cores},
                configurable: true,
            }});
            """
        )

    async def _patch_chrome_runtime(self, page: Any) -> None:
        await page.add_init_script(
            """
            window.chrome = {
                runtime: {},
                loadTimes: function() {},
                csi: function() {},
                app: {},
            };
            """
        )

    async def _patch_device_memory(self, page: Any) -> None:
        memory = random.choice([4, 8])
        await page.add_init_script(
            f"""
            Object.defineProperty(navigator, 'deviceMemory', {{
                get: () => {memory},
                configurable: true,
            }});
            """
        )
