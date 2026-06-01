"""
Incremental crawling — HEAD-based modification checks,
sitemap parsing, and crawl frontier prioritization.
"""

from __future__ import annotations

import asyncio
import gzip
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import httpx
from loguru import logger

from scraper.core.retry import RetryHandler


@dataclass
class SitemapEntry:
    url: str
    lastmod: datetime | None = None
    changefreq: str | None = None
    priority: float | None = None


class IncrementalCrawler:
    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        retry_handler: RetryHandler | None = None,
    ):
        self._client = client
        self._owned_client = client is None
        self._retry_handler = retry_handler or RetryHandler(max_retries=2)

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=True,
                headers={"user-agent": "IncrementalCrawler/1.0"},
            )
        return self._client

    async def check_modified(
        self,
        url: str,
        last_crawled: datetime | None = None,
    ) -> tuple[bool, str | None]:
        if last_crawled is None:
            return True, None

        client = await self._get_client()
        headers: dict[str, str] = {}

        if last_crawled.tzinfo is None:
            last_crawled = last_crawled.replace(tzinfo=UTC)

        headers["If-Modified-Since"] = last_crawled.strftime(
            "%a, %d %b %Y %H:%M:%S GMT"
        )

        try:
            response = await self._retry_handler.execute_with_retry(
                lambda: client.head(url, headers=headers)
            )

            etag = response.headers.get("etag")
            if response.status_code == 304:
                return False, etag

            if response.status_code < 400:
                return True, etag

            return True, etag

        except Exception as e:
            logger.warning(f"HEAD check failed for {url}: {e}")
            return True, None

    async def should_crawl(
        self,
        url: str,
        last_crawled: datetime | None = None,
        etag: str | None = None,
    ) -> bool:
        client = await self._get_client()
        headers: dict[str, str] = {}

        if last_crawled is None:
            return True

        if last_crawled.tzinfo is None:
            last_crawled = last_crawled.replace(tzinfo=UTC)

        headers["If-Modified-Since"] = last_crawled.strftime(
            "%a, %d %b %Y %H:%M:%S GMT"
        )

        if etag:
            headers["If-None-Match"] = etag

        try:
            response = await self._retry_handler.execute_with_retry(
                lambda: client.head(url, headers=headers)
            )

            if response.status_code == 304:
                return False

            new_etag = response.headers.get("etag")
            if etag and new_etag and new_etag == etag:
                return False

            return True

        except Exception as e:
            logger.warning(f"should_crawl check failed for {url}: {e}")
            return True

    async def close(self) -> None:
        if self._owned_client and self._client is not None:
            await self._client.aclose()


class SitemapParser:
    def __init__(self, client: httpx.AsyncClient | None = None):
        self._client = client
        self._owned_client = client is None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=True,
                headers={"user-agent": "SitemapParser/1.0"},
            )
        return self._client

    async def fetch_sitemap(self, url: str) -> list[dict[str, Any]]:
        client = await self._get_client()
        response = await client.get(url)

        if response.status_code != 200:
            logger.warning(f"Failed to fetch sitemap {url}: {response.status_code}")
            return []

        raw = response.content
        content_type = response.headers.get("content-type", "")

        if url.endswith(".gz") or "gzip" in content_type:
            raw = gzip.decompress(raw)

        text = raw.decode("utf-8", errors="replace")
        return await self._parse_sitemap_xml(text)

    async def _parse_sitemap_xml(self, text: str) -> list[dict[str, Any]]:
        import xml.etree.ElementTree as ET

        entries: list[dict[str, Any]] = []

        try:
            root = ET.fromstring(text)
        except ET.ParseError as e:
            logger.error(f"Failed to parse sitemap XML: {e}")
            return []

        ns = "http://www.sitemaps.org/schemas/sitemap/0.9"
        ns_map = {"s": ns}

        if root.tag == f"{{{ns}}}sitemapindex":
            tasks = []
            for sitemap_elem in root.findall("s:sitemap", ns_map):
                loc_elem = sitemap_elem.find("s:loc", ns_map)
                if loc_elem is not None and loc_elem.text:
                    tasks.append(self.fetch_sitemap(loc_elem.text.strip()))

            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, list):
                        entries.extend(result)
                    elif isinstance(result, Exception):
                        logger.error(f"Sitemap sub-fetch failed: {result}")

            return entries

        for url_elem in root.findall("s:url", ns_map):
            loc_elem = url_elem.find("s:loc", ns_map)
            if loc_elem is None or not loc_elem.text:
                continue

            entry: dict[str, Any] = {"url": loc_elem.text.strip()}

            lastmod_elem = url_elem.find("s:lastmod", ns_map)
            if lastmod_elem is not None and lastmod_elem.text:
                try:
                    entry["lastmod"] = datetime.fromisoformat(
                        lastmod_elem.text.strip().replace("Z", "+00:00")
                    )
                except (ValueError, TypeError):
                    pass

            changefreq_elem = url_elem.find("s:changefreq", ns_map)
            if changefreq_elem is not None and changefreq_elem.text:
                entry["changefreq"] = changefreq_elem.text.strip()

            priority_elem = url_elem.find("s:priority", ns_map)
            if priority_elem is not None and priority_elem.text:
                try:
                    entry["priority"] = float(priority_elem.text.strip())
                except (ValueError, TypeError):
                    pass

            entries.append(entry)

        return entries

    async def get_urls(
        self,
        sitemap_url: str,
        since: datetime | None = None,
    ) -> list[str]:
        if since is not None and since.tzinfo is None:
            since = since.replace(tzinfo=UTC)

        entries = await self.fetch_sitemap(sitemap_url)

        if since is None:
            return [e["url"] for e in entries]

        result: list[str] = []
        for e in entries:
            lastmod = e.get("lastmod")
            if lastmod is not None:
                if lastmod.tzinfo is None:
                    lastmod = lastmod.replace(tzinfo=UTC)
                if lastmod >= since:
                    result.append(e["url"])
            else:
                result.append(e["url"])

        return result

    async def close(self) -> None:
        if self._owned_client and self._client is not None:
            await self._client.aclose()


@dataclass
class CrawlFrontierEntry:
    url: str
    domain: str = ""
    last_crawled: datetime | None = None
    etag: str | None = None
    priority: float = 0.0
    changefreq: str | None = None
    sitemap_priority: float = 0.5
    times_crawled: int = 0
    avg_response_time: float = 0.0
    last_success: bool = True


class CrawlFrontier:
    def __init__(self):
        self._entries: dict[str, CrawlFrontierEntry] = {}
        self._domain_stats: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"avg_response_time": 0.0, "total_crawled": 0, "errors": 0}
        )
        self._lock = asyncio.Lock()

    def add_url(
        self,
        url: str,
        priority: float = 0.0,
        changefreq: str | None = None,
        sitemap_priority: float = 0.5,
    ) -> None:
        domain = urlparse(url).netloc
        if url not in self._entries:
            self._entries[url] = CrawlFrontierEntry(
                url=url,
                domain=domain,
                priority=priority,
                changefreq=changefreq,
                sitemap_priority=sitemap_priority,
            )

    def add_urls(self, urls: list[dict[str, Any]]) -> None:
        for entry in urls:
            self.add_url(
                url=entry["url"],
                priority=entry.get("priority", 0.0),
                changefreq=entry.get("changefreq"),
                sitemap_priority=entry.get("sitemap_priority", 0.5),
            )

    async def get_next_batch(self, size: int = 10) -> list[str]:
        async with self._lock:
            scored: list[tuple[float, str]] = []

            for url, entry in self._entries.items():
                score = self._compute_priority(entry)
                scored.append((score, url))

            scored.sort(key=lambda x: x[0], reverse=True)
            return [url for _, url in scored[:size]]

    def _compute_priority(self, entry: CrawlFrontierEntry) -> float:
        score = 0.0

        if entry.last_crawled is None:
            score += 100.0
        else:
            hours_since = (
                datetime.now(UTC) - entry.last_crawled
            ).total_seconds() / 3600

            if entry.changefreq:
                freq_hours = self._changefreq_to_hours(entry.changefreq)
                if hours_since >= freq_hours:
                    score += 50.0
                score += min(hours_since / freq_hours, 1.0) * 30.0
            else:
                score += min(hours_since / 24, 1.0) * 20.0

        domain = entry.domain
        stats = self._domain_stats.get(domain, {})
        total = stats.get("total_crawled", 0)
        errors = stats.get("errors", 0)
        if total > 0:
            error_rate = errors / total
            if error_rate > 0.5:
                score -= 20.0

        score += entry.sitemap_priority * 10.0
        score += entry.priority

        if entry.avg_response_time > 0:
            score -= min(entry.avg_response_time / 10.0, 10.0)

        return score

    async def mark_crawled(
        self,
        url: str,
        success: bool,
        response_time: float,
    ) -> None:
        async with self._lock:
            entry = self._entries.get(url)
            if entry is None:
                return

            entry.last_crawled = datetime.now(UTC)
            entry.times_crawled += 1
            entry.last_success = success

            alpha = 0.3
            entry.avg_response_time = (
                alpha * response_time
                + (1 - alpha) * entry.avg_response_time
            )

            domain = entry.domain
            stats = self._domain_stats[domain]
            stats["total_crawled"] += 1
            if not success:
                stats["errors"] += 1
            stats["avg_response_time"] = (
                alpha * response_time
                + (1 - alpha) * stats["avg_response_time"]
            )

    def update_etag(self, url: str, etag: str | None) -> None:
        entry = self._entries.get(url)
        if entry is not None:
            entry.etag = etag

    def remove_url(self, url: str) -> None:
        self._entries.pop(url, None)

    def size(self) -> int:
        return len(self._entries)

    def pending_count(self) -> int:
        return sum(
            1 for e in self._entries.values() if e.last_crawled is None
        )

    def _changefreq_to_hours(self, changefreq: str) -> float:
        mapping = {
            "always": 0.5,
            "hourly": 1,
            "daily": 24,
            "weekly": 168,
            "monthly": 720,
            "yearly": 8760,
            "never": 87600,
        }
        return mapping.get(changefreq, 24)
