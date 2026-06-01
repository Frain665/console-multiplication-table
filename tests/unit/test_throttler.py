"""
Тесты троттлера.
"""

from __future__ import annotations

import pytest

from scraper.core.throttler import Throttler


@pytest.mark.asyncio
async def test_throttler_disabled():
    throttler = Throttler(enabled=False)
    await throttler.acquire("https://example.com")
    # Should not block


@pytest.mark.asyncio
async def test_throttler_enabled():
    throttler = Throttler(enabled=True, min_delay=0.01, max_delay=0.1, auto_throttle_enabled=False)
    import time
    start = time.monotonic()
    await throttler.acquire("https://example.com")
    await throttler.acquire("https://example.com")
    elapsed = time.monotonic() - start
    assert elapsed >= 0.01


@pytest.mark.asyncio
async def test_throttler_per_domain():
    throttler = Throttler(enabled=True, min_delay=0.01, max_delay=0.1, auto_throttle_enabled=False, respect_robots=False)
    import time
    start = time.monotonic()
    await throttler.acquire("https://a.com/page1")
    await throttler.acquire("https://b.com/page1")
    elapsed = time.monotonic() - start
    assert elapsed < 0.02  # Different domains, no delay


def test_throttler_record_response():
    throttler = Throttler(enabled=True, adaptive=True)
    throttler.record_response("https://example.com", 0.5, 200)
    throttler.record_response("https://example.com", 0.3, 429)
    # Should increase delay after 429
    assert throttler._domain_delays["example.com"] > throttler.min_delay
