"""
Тесты retry handler.
"""

from __future__ import annotations

import pytest

from scraper.core.retry import RetryHandler, RetryPolicy, RetryableStatusError


@pytest.mark.asyncio
async def test_retry_success_first_attempt():
    handler = RetryHandler(max_retries=3, base_delay=0.01)
    result = await handler.execute_with_retry(lambda: _async_return("success"))
    assert result == "success"


@pytest.mark.asyncio
async def test_retry_eventually_succeeds():
    handler = RetryHandler(max_retries=3, base_delay=0.01)
    attempts = [0]

    async def flaky():
        attempts[0] += 1
        if attempts[0] < 3:
            raise ConnectionError("Temporary error")
        return "success"

    result = await handler.execute_with_retry(flaky)
    assert result == "success"
    assert attempts[0] == 3


@pytest.mark.asyncio
async def test_retry_exhausted():
    handler = RetryHandler(max_retries=2, base_delay=0.01)
    attempts = [0]

    async def always_fails():
        attempts[0] += 1
        raise ConnectionError("Persistent error")

    with pytest.raises(ConnectionError):
        await handler.execute_with_retry(always_fails)
    assert attempts[0] == 3


@pytest.mark.asyncio
async def test_retry_on_status():
    handler = RetryHandler(max_retries=1, base_delay=0.01)
    attempts = [0]

    async def flaky_status():
        attempts[0] += 1
        return _create_response(503)

    with pytest.raises(RetryableStatusError):
        await handler.execute_with_retry(flaky_status)
    assert attempts[0] == 2


def test_compute_delay():
    policy = RetryPolicy(base_delay=1.0, jitter=False)
    handler = RetryHandler(policy=policy)

    delay_0 = handler._compute_delay(0, policy)
    delay_1 = handler._compute_delay(1, policy)
    delay_2 = handler._compute_delay(2, policy)

    assert delay_0 == 1.0
    assert delay_1 == 2.0
    assert delay_2 == 4.0


def test_compute_delay_with_max():
    policy = RetryPolicy(base_delay=10.0, max_delay=15.0, jitter=False)
    handler = RetryHandler(policy=policy)

    delay = handler._compute_delay(3, policy)
    assert delay == 15.0


def test_compute_delay_with_jitter():
    policy = RetryPolicy(base_delay=10.0, jitter=True, jitter_factor=0.1)
    handler = RetryHandler(policy=policy)

    delays = set()
    for _ in range(100):
        delays.add(handler._compute_delay(1, policy))
    assert len(delays) > 1


async def _async_return(value):
    return value


def _create_response(status_code: int):
    class FakeResponse:
        def __init__(self, code):
            self.status_code = code
    return FakeResponse(status_code)
