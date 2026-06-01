"""
JS rendering per-spider configuration: wait, click, scroll, inject scripts.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from loguru import logger


@dataclass
class JSRenderConfig:
    wait_selector: str | None = None
    wait_time: float = 0.0
    click_before: list[str] = field(default_factory=list)
    scroll_to_bottom: bool = False
    inject_scripts: list[str] = field(default_factory=list)
    block_resources: list[str] = field(default_factory=list)
    screenshot: bool = False
    evaluate: str | None = None
    wait_until: str = "networkidle"
    timeout: float = 30.0


class JSRenderer:
    @staticmethod
    async def prepare_page(page: Any, config: JSRenderConfig):
        if config.block_resources:
            await page.route("**/*", lambda route: (
                route.abort() if route.request.resource_type in config.block_resources
                else route.continue_()
            ))

        for script in config.inject_scripts:
            await page.add_init_script(script)

    @staticmethod
    async def render(engine: Any, url: str, config: JSRenderConfig) -> dict[str, Any] | None:
        if not hasattr(engine, "_get_playwright_page"):
            logger.error("JSRenderer: engine does not support Playwright pages")
            return None

        page = await engine._get_playwright_page()
        try:
            await JSRenderer.prepare_page(page, config)

            response = await page.goto(url, wait_until=config.wait_until, timeout=int(config.timeout * 1000))
            if response is None:
                raise RuntimeError(f"No response from {url}")

            for selector in config.click_before:
                try:
                    await page.wait_for_selector(selector, timeout=5000)
                    await page.click(selector)
                    await asyncio.sleep(0.5)
                except Exception as e:
                    logger.debug(f"JSRenderer: click on '{selector}' failed: {e}")

            if config.wait_selector:
                try:
                    await page.wait_for_selector(config.wait_selector, timeout=int(config.timeout * 1000))
                except Exception as e:
                    logger.debug(f"JSRenderer: wait for '{config.wait_selector}' failed: {e}")

            if config.wait_time > 0:
                await asyncio.sleep(config.wait_time)

            if config.scroll_to_bottom:
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(1.0)

            if config.evaluate:
                result = await page.evaluate(config.evaluate)
            else:
                result = None

            content = await page.content()

            screenshot_data = None
            if config.screenshot:
                screenshot_data = await page.screenshot(full_page=True)

            return {
                "url": page.url,
                "status_code": response.status,
                "headers": dict(response.headers),
                "text": content,
                "content": content.encode("utf-8"),
                "backend": "playwright",
                "js_result": result,
                "screenshot": screenshot_data,
            }
        except Exception as e:
            logger.error(f"JSRenderer: render failed for {url}: {e}")
            return None
        finally:
            await page.close()


def apply_js_config_to_request(request: Any, config: JSRenderConfig):
    request.use_playwright = True
    request.metadata["js_config"] = {
        "wait_selector": config.wait_selector,
        "wait_time": config.wait_time,
        "click_before": config.click_before,
        "scroll_to_bottom": config.scroll_to_bottom,
        "inject_scripts": config.inject_scripts,
        "block_resources": config.block_resources,
        "screenshot": config.screenshot,
        "evaluate": config.evaluate,
        "wait_until": config.wait_until,
        "timeout": config.timeout,
    }
