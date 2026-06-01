"""
Обработка повторных попыток с exponential backoff и jitter.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from loguru import logger


@dataclass
class RetryPolicy:
    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    jitter: bool = True
    jitter_factor: float = 0.1
    backoff_multiplier: float = 2.0
    retryable_statuses: set[int] = field(
        default_factory=lambda: {429, 500, 502, 503, 504}
    )
    retryable_exceptions: tuple[type[Exception], ...] = (
        ConnectionError,
        TimeoutError,
        OSError,
    )


class RetryHandler:
    def __init__(self, policy: RetryPolicy | None = None, **kwargs):
        self.policy = policy or RetryPolicy(**kwargs)

    async def execute_with_retry(
        self,
        coro_factory: Callable[[], Awaitable[Any]],
        policy: RetryPolicy | None = None,
    ) -> Any:
        p = policy or self.policy
        last_exception: Exception | None = None

        for attempt in range(p.max_retries + 1):
            try:
                result = await coro_factory()
                if hasattr(result, "status_code") and result.status_code in p.retryable_statuses:
                    raise RetryableStatusError(
                        f"Status {result.status_code}", status_code=result.status_code
                    )
                return result

            except RetryableStatusError as e:
                last_exception = e
                if attempt < p.max_retries:
                    delay = self._compute_delay(attempt, p)
                    logger.warning(
                        f"Retry {attempt + 1}/{p.max_retries} after status {e.status_code}, "
                        f"waiting {delay:.2f}s"
                    )
                    await asyncio.sleep(delay)
                else:
                    raise

            except p.retryable_exceptions as e:
                last_exception = e
                if attempt < p.max_retries:
                    delay = self._compute_delay(attempt, p)
                    logger.warning(
                        f"Retry {attempt + 1}/{p.max_retries} after {type(e).__name__}, "
                        f"waiting {delay:.2f}s"
                    )
                    await asyncio.sleep(delay)
                else:
                    raise

        if last_exception:
            raise last_exception

    def _compute_delay(self, attempt: int, policy: RetryPolicy) -> float:
        delay = policy.base_delay * (policy.backoff_multiplier ** attempt)
        delay = min(delay, policy.max_delay)
        if policy.jitter:
            jitter_range = delay * policy.jitter_factor
            delay += random.uniform(-jitter_range, jitter_range)
            delay = max(0, delay)
        return delay


class RetryableStatusError(Exception):
    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.status_code = status_code
