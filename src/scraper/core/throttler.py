"""
Адаптивный rate limiter с уважением robots.txt.
Поддерживает per-domain задержки и автоматическую регулировку.
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from typing import Optional

import httpx
from loguru import logger


class RobotsTxtParser:
    def __init__(self):
        self._cache: dict[str, dict[str, Any]] = {}
        self._client: Optional[httpx.AsyncClient] = None

    async def get_crawl_delay(self, url: str, user_agent: str = "*") -> float:
        domain = self._get_domain(url)
        if domain not in self._cache:
            await self._fetch_robots(domain)
        rules = self._cache.get(domain, {})
        agent_rules = rules.get(user_agent, rules.get("*", {}))
        return float(agent_rules.get("crawl_delay", 0))

    def is_allowed(self, url: str, user_agent: str = "*") -> bool:
        domain = self._get_domain(url)
        rules = self._cache.get(domain, {})
        agent_rules = rules.get(user_agent, rules.get("*", {}))
        disallowed = agent_rules.get("disallowed", [])
        path = "/" + "/".join(url.split("/")[3:])
        for pattern in disallowed:
            if pattern in path:
                return False
        return True

    async def _fetch_robots(self, domain: str):
        robots_url = f"https://{domain}/robots.txt"
        try:
            if self._client is None:
                self._client = httpx.AsyncClient(timeout=10)
            resp = await self._client.get(robots_url)
            if resp.status_code == 200:
                self._cache[domain] = self._parse_robots(resp.text)
        except Exception:
            self._cache[domain] = {}

    def _parse_robots(self, text: str) -> dict[str, Any]:
        rules: dict[str, Any] = {}
        current_agent = "*"
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("User-agent"):
                current_agent = line.split(":", 1)[1].strip()
                if current_agent not in rules:
                    rules[current_agent] = {"disallowed": [], "allowed": [], "crawl_delay": 0}
            elif line.startswith("Disallow"):
                path = line.split(":", 1)[1].strip()
                if path:
                    rules[current_agent]["disallowed"].append(path)
            elif line.startswith("Allow"):
                path = line.split(":", 1)[1].strip()
                if path:
                    rules[current_agent]["allowed"].append(path)
            elif line.startswith("Crawl-delay"):
                delay = line.split(":", 1)[1].strip()
                try:
                    rules[current_agent]["crawl_delay"] = float(delay)
                except ValueError:
                    pass
        return rules

    @staticmethod
    def _get_domain(url: str) -> str:
        from urllib.parse import urlparse
        return urlparse(url).netloc

    async def close(self):
        if self._client:
            await self._client.aclose()


class Throttler:
    def __init__(
        self,
        enabled: bool = True,
        min_delay: float = 1.0,
        max_delay: float = 5.0,
        adaptive: bool = True,
        respect_robots: bool = True,
        auto_throttle_enabled: bool = True,
        auto_throttle_start_delay: float = 1.0,
        auto_throttle_max_delay: float = 60.0,
        auto_throttle_target_concurrency: float = 1.0,
    ):
        self.enabled = enabled
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.adaptive = adaptive
        self.respect_robots = respect_robots
        self.auto_throttle_enabled = auto_throttle_enabled
        self.auto_throttle_start_delay = auto_throttle_start_delay
        self.auto_throttle_max_delay = auto_throttle_max_delay
        self.auto_throttle_target_concurrency = auto_throttle_target_concurrency

        self._last_request: dict[str, float] = defaultdict(float)
        self._domain_delays: dict[str, float] = defaultdict(lambda: min_delay)
        self._response_times: dict[str, list[float]] = defaultdict(list)
        self._lock = asyncio.Lock()
        self._robots_parser = RobotsTxtParser() if respect_robots else None

    async def acquire(self, url: str):
        if not self.enabled:
            return

        domain = self._get_domain(url)

        async with self._lock:
            delay = self._domain_delays[domain]

            if self.respect_robots and self._robots_parser:
                robots_delay = await self._robots_parser.get_crawl_delay(url)
                delay = max(delay, robots_delay)

            if self.auto_throttle_enabled:
                delay = max(delay, self.auto_throttle_start_delay)

            delay = min(delay, self.max_delay)

            elapsed = time.monotonic() - self._last_request[domain]
            if elapsed < delay:
                wait = delay - elapsed
                logger.debug(f"Throttling {domain}: waiting {wait:.2f}s")
                await asyncio.sleep(wait)

            self._last_request[domain] = time.monotonic()

    def record_response(self, url: str, response_time: float, status: int):
        if not self.adaptive:
            return

        domain = self._get_domain(url)
        times = self._response_times[domain]
        times.append(response_time)
        if len(times) > 20:
            times.pop(0)

        avg_time = sum(times) / len(times)

        if status >= 400 or status == 429:
            self._domain_delays[domain] = min(
                self._domain_delays[domain] * 2, self.max_delay
            )
            logger.warning(f"Backing off {domain} (status={status}, delay={self._domain_delays[domain]:.2f}s)")
        elif avg_time < 0.5 and self._domain_delays[domain] > self.min_delay:
            self._domain_delays[domain] = max(
                self._domain_delays[domain] * 0.9, self.min_delay
            )

    @staticmethod
    def _get_domain(url: str) -> str:
        from urllib.parse import urlparse
        return urlparse(url).netloc

    async def close(self):
        if self._robots_parser:
            await self._robots_parser.close()
