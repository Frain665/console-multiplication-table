from __future__ import annotations

from abc import ABC
from typing import Any

from loguru import logger

from scraper.core.spider import Spider


class ItemPipeline(ABC):
    async def process_item(self, item: dict, spider: Spider) -> dict | None:
        return item

    async def open_spider(self, spider: Spider):
        pass

    async def close_spider(self, spider: Spider):
        pass


class FilterPipeline(ItemPipeline):
    def __init__(self, conditions: dict[str, Any] | None = None):
        self._conditions = conditions or {}

    async def process_item(self, item: dict, spider: Spider) -> dict | None:
        for field, expected in self._conditions.items():
            actual = item.get(field)
            if callable(expected):
                if not expected(actual):
                    logger.debug(f"FilterPipeline dropped item (field={field})")
                    return None
            elif actual != expected:
                logger.debug(f"FilterPipeline dropped item (field={field}: {actual} != {expected})")
                return None
        return item


class DuplicatePipeline(ItemPipeline):
    def __init__(self, url_field: str = "url", use_bloom: bool = True, capacity: int = 100_000, error_rate: float = 0.001):
        self._url_field = url_field
        self._use_bloom = use_bloom
        self._capacity = capacity
        self._error_rate = error_rate
        self._seen: set[str] | None = None
        self._bloom: Any = None
        self._duplicates = 0

    async def open_spider(self, spider: Spider):
        if self._use_bloom:
            try:
                from bloom_filter2 import BloomFilter
                self._bloom = BloomFilter(max_elements=self._capacity, error_rate=self._error_rate)
            except ImportError:
                logger.warning("bloom-filter2 not available, falling back to set")
                self._use_bloom = False
        if not self._use_bloom:
            self._seen = set()

    async def process_item(self, item: dict, spider: Spider) -> dict | None:
        url = item.get(self._url_field)
        if url is None:
            return item

        if self._use_bloom and self._bloom is not None:
            if url in self._bloom:
                self._duplicates += 1
                logger.debug(f"DuplicatePipeline dropped duplicate (url={url})")
                return None
            self._bloom.add(url)
        elif self._seen is not None:
            if url in self._seen:
                self._duplicates += 1
                logger.debug(f"DuplicatePipeline dropped duplicate (url={url})")
                return None
            self._seen.add(url)

        return item

    async def close_spider(self, spider: Spider):
        logger.info(f"DuplicatePipeline: {self._duplicates} duplicates filtered")


class CleanPipeline(ItemPipeline):
    def __init__(self, strip_fields: bool = True, remove_nulls: bool = True, truncate_fields: dict[str, int] | None = None):
        self._strip_fields = strip_fields
        self._remove_nulls = remove_nulls
        self._truncate_fields = truncate_fields or {}

    async def process_item(self, item: dict, spider: Spider) -> dict | None:
        cleaned: dict[str, Any] = {}

        for key, value in item.items():
            if value is None and self._remove_nulls:
                continue

            if isinstance(value, str):
                if self._strip_fields:
                    value = value.strip()
                max_len = self._truncate_fields.get(key)
                if max_len is not None and len(value) > max_len:
                    value = value[:max_len]

            if value == "" and self._remove_nulls:
                continue

            cleaned[key] = value

        return cleaned


class ValidatePipeline(ItemPipeline):
    def __init__(self, required_fields: list[str] | None = None, drop_invalid: bool = True):
        self._required_fields = required_fields or []
        self._drop_invalid = drop_invalid
        self._dropped = 0

    async def process_item(self, item: dict, spider: Spider) -> dict | None:
        missing = [f for f in self._required_fields if f not in item or item[f] is None or item[f] == ""]
        if missing:
            logger.warning(f"ValidatePipeline: missing fields {missing} in {item.get('url', '?')}")
            self._dropped += 1
            if self._drop_invalid:
                return None
        return item

    async def close_spider(self, spider: Spider):
        if self._dropped:
            logger.info(f"ValidatePipeline: {self._dropped} items dropped (missing required fields)")


class DatabasePipeline(ItemPipeline):
    def __init__(self, database: Any, table_model: Any | None = None):
        self._db = database
        self._table_model = table_model
        self._saved = 0
        self._errors = 0

    async def process_item(self, item: dict, spider: Spider) -> dict | None:
        try:
            if hasattr(self._db, "save_page"):
                await self._db.save_page(item)
            elif hasattr(self._db, "insert"):
                await self._db.insert(item)
            else:
                logger.error("DatabasePipeline: database has no save_page or insert method")
                return item
            self._saved += 1
        except Exception as e:
            self._errors += 1
            logger.error(f"DatabasePipeline: failed to save item: {e}")
        return item

    async def close_spider(self, spider: Spider):
        logger.info(f"DatabasePipeline: saved {self._saved} items, {self._errors} errors")


class ExportPipeline(ItemPipeline):
    def __init__(self, exporter: Any, filename: str = "export", batch_size: int = 100):
        self._exporter = exporter
        self._filename = filename
        self._batch_size = batch_size
        self._buffer: list[dict[str, Any]] = []
        self._total = 0

    async def process_item(self, item: dict, spider: Spider) -> dict | None:
        self._buffer.append(item)
        if len(self._buffer) >= self._batch_size:
            await self._flush()
        return item

    async def _flush(self):
        if not self._buffer:
            return
        try:
            self._exporter.export(self._buffer, self._filename)
            self._total += len(self._buffer)
        except Exception as e:
            logger.error(f"ExportPipeline: export failed: {e}")
        self._buffer.clear()

    async def close_spider(self, spider: Spider):
        await self._flush()
        logger.info(f"ExportPipeline: exported {self._total} items")


class PipelineManager:
    def __init__(self, pipelines: list[ItemPipeline] | None = None):
        self._pipelines = pipelines or []

    def add_pipeline(self, pipeline: ItemPipeline):
        self._pipelines.append(pipeline)

    async def open_spider(self, spider: Spider):
        for p in self._pipelines:
            await p.open_spider(spider)

    async def process_item(self, item: dict, spider: Spider) -> dict | None:
        for p in self._pipelines:
            if item is None:
                break
            item = await p.process_item(item, spider)
        return item

    async def close_spider(self, spider: Spider):
        for p in self._pipelines:
            await p.close_spider(spider)

    @property
    def pipelines(self) -> list[ItemPipeline]:
        return list(self._pipelines)
