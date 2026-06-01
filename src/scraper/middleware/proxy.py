"""
Пул прокси с ротацией: round-robin, random, weighted.
Автоматическая проверка работоспособности.
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import httpx
from loguru import logger


@dataclass
class Proxy:
    url: str
    weight: int = 1
    failures: int = 0
    is_working: bool = True
    latency: float = 0.0
    protocol: str = "http"


class ProxyRotator:
    def __init__(
        self,
        enabled: bool = False,
        rotation: str = "round_robin",
        list_path: Optional[str] = None,
        check_url: str = "https://httpbin.org/ip",
        check_timeout: int = 10,
        refresh_interval: int = 300,
        max_failures: int = 3,
    ):
        self.enabled = enabled
        self.rotation = rotation
        self.check_url = check_url
        self.check_timeout = check_timeout
        self.refresh_interval = refresh_interval
        self.max_failures = max_failures

        self._proxies: list[Proxy] = []
        self._index = 0
        self._lock = asyncio.Lock()

        if list_path:
            self._load_from_file(list_path)

    def _load_from_file(self, path: str):
        p = Path(path)
        if p.exists():
            for line in p.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    self._proxies.append(Proxy(url=line))
            logger.info(f"Loaded {len(self._proxies)} proxies from {path}")

    def add_proxy(self, url: str, weight: int = 1):
        self._proxies.append(Proxy(url=url, weight=weight))

    async def get_proxy(self) -> Optional[str]:
        if not self.enabled or not self._proxies:
            return None

        async with self._lock:
            working = [p for p in self._proxies if p.is_working]
            if not working:
                logger.warning("No working proxies available")
                return None

            if self.rotation == "round_robin":
                proxy = working[self._index % len(working)]
                self._index += 1
            elif self.rotation == "weighted":
                total_weight = sum(p.weight for p in working)
                r = random.uniform(0, total_weight)
                cumulative = 0
                proxy = working[0]
                for p in working:
                    cumulative += p.weight
                    if r <= cumulative:
                        proxy = p
                        break
            else:
                proxy = random.choice(working)

            return proxy.url

    async def mark_failed(self, proxy_url: str):
        async with self._lock:
            for proxy in self._proxies:
                if proxy.url == proxy_url:
                    proxy.failures += 1
                    if proxy.failures >= self.max_failures:
                        proxy.is_working = False
                        logger.warning(f"Proxy marked as dead: {proxy_url}")
                    break

    async def mark_success(self, proxy_url: str):
        async with self._lock:
            for proxy in self._proxies:
                if proxy.url == proxy_url:
                    proxy.failures = 0
                    break

    async def check_all(self):
        if not self._proxies:
            return
        async with httpx.AsyncClient(timeout=self.check_timeout) as client:
            tasks = [self._check_proxy(client, p) for p in self._proxies]
            await asyncio.gather(*tasks)
        working = sum(1 for p in self._proxies if p.is_working)
        logger.info(f"Proxy check complete: {working}/{len(self._proxies)} working")

    async def _check_proxy(self, client: httpx.AsyncClient, proxy: Proxy):
        try:
            start = asyncio.get_event_loop().time()
            resp = await client.get(
                self.check_url,
                proxies={"http://": proxy.url, "https://": proxy.url},
            )
            elapsed = asyncio.get_event_loop().time() - start
            if resp.status_code == 200:
                proxy.is_working = True
                proxy.latency = elapsed
                proxy.failures = 0
            else:
                proxy.failures += 1
        except Exception:
            proxy.failures += 1
            if proxy.failures >= self.max_failures:
                proxy.is_working = False
