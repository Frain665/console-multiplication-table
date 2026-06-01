"""
HTTP-кэш с поддержкой SQLite, Redis и in-memory бэкендов.
Поддержка TTL, игнорирование query-параметров.
"""

from __future__ import annotations

import hashlib
import json
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import aiosqlite
from loguru import logger


class CacheBackend(ABC):
    @abstractmethod
    async def get(self, key: str) -> dict[str, Any] | None: ...

    @abstractmethod
    async def set(self, key: str, value: dict[str, Any], ttl: int): ...

    @abstractmethod
    async def delete(self, key: str): ...

    @abstractmethod
    async def clear(self): ...

    @abstractmethod
    async def size(self) -> int: ...


class MemoryBackend(CacheBackend):
    def __init__(self, max_size: int = 500):
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._max_size = max_size

    async def get(self, key: str) -> dict[str, Any] | None:
        if key not in self._cache:
            return None
        expires, value = self._cache[key]
        if time.monotonic() > expires:
            del self._cache[key]
            return None
        return value

    async def set(self, key: str, value: dict[str, Any], ttl: int):
        if len(self._cache) >= self._max_size:
            oldest = min(self._cache.keys(), key=lambda k: self._cache[k][0])
            del self._cache[oldest]
        self._cache[key] = (time.monotonic() + ttl, value)

    async def delete(self, key: str):
        self._cache.pop(key, None)

    async def clear(self):
        self._cache.clear()

    async def size(self) -> int:
        return len(self._cache)


class SQLiteBackend(CacheBackend):
    def __init__(self, db_path: str = "data/cache.db", max_size: int = 500):
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._max_size = max_size
        self._conn: aiosqlite.Connection | None = None

    async def _get_conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            self._conn = await aiosqlite.connect(str(self._path))
            self._conn.row_factory = aiosqlite.Row
            await self._conn.execute(
                "CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT, expires REAL)"
            )
            await self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_expires ON cache(expires)"
            )
            await self._conn.commit()
        return self._conn

    async def get(self, key: str) -> dict[str, Any] | None:
        conn = await self._get_conn()
        cursor = await conn.execute(
            "SELECT value, expires FROM cache WHERE key = ?", (key,)
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        value_json, expires = row
        if time.monotonic() > expires:
            await conn.execute("DELETE FROM cache WHERE key = ?", (key,))
            await conn.commit()
            return None
        return json.loads(value_json)

    async def set(self, key: str, value: dict[str, Any], ttl: int):
        conn = await self._get_conn()
        expires = time.monotonic() + ttl
        await conn.execute(
            "INSERT OR REPLACE INTO cache (key, value, expires) VALUES (?, ?, ?)",
            (key, json.dumps(value), expires),
        )
        await conn.commit()
        cursor = await conn.execute("SELECT COUNT(*) FROM cache")
        count = (await cursor.fetchone())[0]
        if count > self._max_size:
            await conn.execute(
                "DELETE FROM cache WHERE key IN (SELECT key FROM cache ORDER BY expires ASC LIMIT ?)",
                (count - self._max_size,),
            )
            await conn.commit()

    async def delete(self, key: str):
        conn = await self._get_conn()
        await conn.execute("DELETE FROM cache WHERE key = ?", (key,))
        await conn.commit()

    async def clear(self):
        conn = await self._get_conn()
        await conn.execute("DELETE FROM cache")
        await conn.commit()

    async def size(self) -> int:
        conn = await self._get_conn()
        cursor = await conn.execute("SELECT COUNT(*) FROM cache")
        return (await cursor.fetchone())[0]

    async def close(self):
        if self._conn:
            await self._conn.close()
            self._conn = None


class CacheMiddleware:
    def __init__(
        self,
        enabled: bool = True,
        backend: str = "sqlite",
        ttl: int = 3600,
        max_size: int = 500,
        ignore_params: list[str] | None = None,
    ):
        self.enabled = enabled
        self.ttl = ttl
        self.ignore_params = ignore_params or []

        backends = {
            "memory": MemoryBackend,
            "sqlite": SQLiteBackend,
        }
        backend_cls = backends.get(backend, SQLiteBackend)
        self._backend: CacheBackend = backend_cls(max_size=max_size)

        self._hits = 0
        self._misses = 0

        logger.info(f"Cache initialized: backend={backend}, ttl={ttl}s, max_size={max_size}")

    def _normalize_url(self, url: str) -> str:
        parsed = urlparse(url)
        params = parse_qs(parsed.query, keep_blank_values=True)
        for key in self.ignore_params:
            params.pop(key, None)
        sorted_params = urlencode(sorted(params.items()), doseq=True)
        normalized = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        if sorted_params:
            normalized += f"?{sorted_params}"
        return normalized

    def _make_key(self, url: str) -> str:
        normalized = self._normalize_url(url)
        return hashlib.sha256(normalized.encode()).hexdigest()

    async def get(self, url: str) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        key = self._make_key(url)
        result = await self._backend.get(key)
        if result:
            self._hits += 1
            return result
        self._misses += 1
        return None

    async def set(self, url: str, response: dict[str, Any], ttl: int | None = None):
        if not self.enabled:
            return
        key = self._make_key(url)
        await self._backend.set(key, response, ttl or self.ttl)

    async def invalidate(self, url: str):
        key = self._make_key(url)
        await self._backend.delete(key)

    async def clear(self):
        await self._backend.clear()
        self._hits = 0
        self._misses = 0

    async def size(self) -> int:
        return await self._backend.size()

    async def close(self):
        if hasattr(self._backend, "close"):
            await self._backend.close()

    @property
    def hit_rate(self) -> float:
        total = self._hits + self._misses
        return self._hits / total if total > 0 else 0.0
