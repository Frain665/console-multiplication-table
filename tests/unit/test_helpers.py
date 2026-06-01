"""
Тесты вспомогательных функций.
"""

from __future__ import annotations

from scraper.utils.helpers import (
    normalize_url,
    extract_domain,
    sanitize_filename,
    chunk_list,
    truncate_text,
    url_fingerprint,
)


def test_normalize_url():
    assert normalize_url("example.com") == "https://example.com"
    assert normalize_url("//example.com") == "https://example.com"
    assert normalize_url("/path", "https://base.com") == "https://base.com/path"


def test_extract_domain():
    assert extract_domain("https://www.example.com/path") == "www.example.com"
    assert extract_domain("http://example.com") == "example.com"


def test_sanitize_filename():
    assert sanitize_filename('file<>:"/\\|?*name') == "file_________name"
    assert sanitize_filename("  spaced  name  ") == "spaced_name"


def test_chunk_list():
    items = [1, 2, 3, 4, 5, 6, 7]
    chunks = chunk_list(items, 3)
    assert chunks == [[1, 2, 3], [4, 5, 6], [7]]


def test_truncate_text():
    long_text = "hello world " * 100
    truncated = truncate_text(long_text, max_length=50)
    assert len(truncated) <= 53
    assert truncated.endswith("...")


def test_truncate_text_short():
    assert truncate_text("hello", max_length=100) == "hello"


def test_url_fingerprint():
    fp1 = url_fingerprint("https://example.com")
    fp2 = url_fingerprint("https://example.org")
    assert fp1 != fp2
    assert len(fp1) == 16
