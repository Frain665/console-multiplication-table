"""
Redis + Celery очередь задач.
Bloom фильтр для дедупликации URL.
"""

from __future__ import annotations

import hashlib
from typing import Any

from loguru import logger

try:
    from celery import Celery
except ImportError:
    Celery = None  # type: ignore


app: Any = None
if Celery is not None:
    app = Celery("scraper")
    app.config_from_object("pyproject.toml", namespace="celery")


class TaskQueue:
    def __init__(
        self,
        url: str = "redis://localhost:6379/0",
        max_retries: int = 3,
        task_timeout: int = 600,
    ):
        self._url = url
        self._max_retries = max_retries
        self._task_timeout = task_timeout
        self._redis = None
        self._bloom = None

    async def _get_redis(self):
        if self._redis is None:
            import redis.asyncio as aioredis
            self._redis = await aioredis.from_url(
                self._url, decode_responses=True
            )
        return self._redis

    async def push(self, queue: str, data: dict[str, Any], priority: int = 0):
        r = await self._get_redis()
        key = f"queue:{queue}"
        payload = str(data)
        if priority:
            await r.zadd(key, {payload: priority})
        else:
            await r.lpush(key, payload)
        logger.debug(f"Pushed to queue '{queue}': {data.get('url', '')}")

    async def pop(self, queue: str, timeout: int = 0) -> dict[str, Any] | None:
        r = await self._get_redis()
        key = f"queue:{queue}"
        result = await r.brpop(key, timeout=timeout)
        if result:
            import json
            return json.loads(result[1])
        return None

    async def queue_size(self, queue: str) -> int:
        r = await self._get_redis()
        return await r.llen(f"queue:{queue}")

    async def url_seen(self, url: str) -> bool:
        return await self._check_bloom(url)

    async def mark_seen(self, url: str):
        await self._add_bloom(url)

    async def _check_bloom(self, url: str) -> bool:
        r = await self._get_redis()
        key = "bloom:urls"
        fp = hashlib.sha256(url.encode()).hexdigest()
        return bool(await r.getbit(key, int(fp[:15], 16) % (10 ** 7)))

    async def _add_bloom(self, url: str):
        r = await self._get_redis()
        key = "bloom:urls"
        fp = hashlib.sha256(url.encode()).hexdigest()
        await r.setbit(key, int(fp[:15], 16) % (10 ** 7), 1)

    async def close(self):
        if self._redis:
            await self._redis.close()
            logger.info("Redis connection closed")


if app is not None:
    @app.task(bind=True, max_retries=3, soft_time_limit=600)
    def crawl_task(self, url: str, spider_name: str, **kwargs):
        from scraper.core.engine import Engine
        from scraper.core.models import Request
        from scraper.ui.cli import get_spider

        engine = Engine()
        spider_cls = get_spider(spider_name)
        if spider_cls is None:
            raise ValueError(f"Spider '{spider_name}' not found")

        import asyncio

        from scraper.utils.logger import setup_logger

        setup_logger()

        async def _run():
            spider = spider_cls(engine=engine)
            request = Request(url=url)
            response = await engine.fetch(request)
            spider_response = spider.SpiderResponse.from_engine_response(response)
            async for item in spider.parse(spider_response):
                await spider.process_item(item)
            await engine.close()

        try:
            loop = asyncio.get_event_loop()
            loop.run_until_complete(_run())
        except Exception as exc:
            logger.error(f"Task failed: {exc}")
            raise self.retry(exc=exc, countdown=60)
