"""
Вспомогательные функции.
"""

from __future__ import annotations

import hashlib
import re
import time
from collections.abc import Callable
from typing import TypeVar
from urllib.parse import urlparse

T = TypeVar("T")


def normalize_url(url: str, base_url: str = "") -> str:
    url = url.strip()
    if url.startswith("//"):
        url = "https:" + url
    elif url.startswith("/") and base_url:
        parsed = urlparse(base_url)
        url = f"{parsed.scheme}://{parsed.netloc}{url}"
    elif not url.startswith("http"):
        url = f"https://{url}"
    return url.rstrip("/")


def extract_domain(url: str) -> str:
    return urlparse(url).netloc


def sanitize_filename(name: str, max_length: int = 200) -> str:
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    name = re.sub(r"\s+", "_", name)
    name = name[:max_length].strip("_")
    return name or "untitled"


def chunk_list(items: list[T], chunk_size: int) -> list[list[T]]:
    return [items[i : i + chunk_size] for i in range(0, len(items), chunk_size)]


def retry_sync(
    func: Callable[[], T],
    max_retries: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    exceptions: tuple = (Exception,),
) -> T:
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            return func()
        except exceptions as e:
            last_exc = e
            if attempt < max_retries:
                wait = delay * (backoff ** attempt)
                time.sleep(wait)
    if last_exc:
        raise last_exc
    raise RuntimeError("Unexpected error in retry_sync")


def truncate_text(text: str, max_length: int = 1000) -> str:
    if len(text) <= max_length:
        return text
    return text[:max_length].rsplit(" ", 1)[0] + "..."


def url_fingerprint(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def parse_size(value: str) -> int:
    value = value.strip().upper()
    multipliers = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}
    for suffix, multiplier in multipliers.items():
        if value.endswith(suffix):
            return int(float(value[: -len(suffix)]) * multiplier)
    return int(value)
