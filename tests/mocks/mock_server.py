"""
Mock HTTP сервер для тестов.
"""

from __future__ import annotations

import json
from typing import Optional

import httpx
import respx
from respx.router import MockRouter


def create_mock_router(base_url: str = "https://example.com") -> MockRouter:
    router = respx.mock(base_url=base_url, assert_all_called=False)

    router.get("/").mock(
        return_value=httpx.Response(
            200,
            text="<!DOCTYPE html><html><body><h1>Home</h1></body></html>",
            headers={"content-type": "text/html"},
        )
    )

    router.get("/api/data").mock(
        return_value=httpx.Response(
            200,
            text=json.dumps({"key": "value"}),
            headers={"content-type": "application/json"},
        )
    )

    router.get("/404").mock(return_value=httpx.Response(404, text="Not Found"))

    router.get("/500").mock(return_value=httpx.Response(500, text="Server Error"))

    router.get("/429").mock(
        return_value=httpx.Response(429, text="Too Many Requests")
    )

    return router
