"""
CAPTCHA solver с поддержкой Anticaptcha, 2Captcha, Capsolver.
"""

from __future__ import annotations

import asyncio
from enum import Enum
from typing import Any, Optional

import httpx
from loguru import logger


class CaptchaType(Enum):
    RECAPTCHAV2 = "recaptchav2"
    RECAPTCHAV3 = "recaptchav3"
    HCAPTCHA = "hcaptcha"
    TURNSTILE = "turnstile"
    IMAGE = "image"
    TEXT = "text"


class CaptchaSolver:
    def __init__(
        self,
        solver: str = "none",
        api_key: str = "",
        auto_detect: bool = True,
        timeout: int = 120,
    ):
        self.solver = solver
        self.api_key = api_key
        self.auto_detect = auto_detect
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None

    async def solve(
        self,
        site_key: str,
        page_url: str,
        captcha_type: CaptchaType = CaptchaType.RECAPTCHAV2,
        **kwargs,
    ) -> Optional[str]:
        if self.solver == "none" or not self.api_key:
            logger.warning("CAPTCHA solver not configured")
            return None

        if self.solver == "anticaptcha":
            return await self._solve_anticaptcha(site_key, page_url, captcha_type, **kwargs)
        elif self.solver == "twocaptcha":
            return await self._solve_twocaptcha(site_key, page_url, captcha_type, **kwargs)
        elif self.solver == "capsolver":
            return await self._solve_capsolver(site_key, page_url, captcha_type, **kwargs)
        else:
            logger.error(f"Unknown CAPTCHA solver: {self.solver}")
            return None

    async def detect_and_solve(self, html: str, page_url: str) -> Optional[str]:
        if not self.auto_detect:
            return None

        captcha_type, site_key = self._detect(html)
        if captcha_type and site_key:
            logger.info(f"Detected {captcha_type.value} CAPTCHA on {page_url}")
            return await self.solve(site_key, page_url, captcha_type)
        return None

    def _detect(self, html: str) -> tuple[Optional[CaptchaType], Optional[str]]:
        import re

        # reCAPTCHA v2
        m = re.search(r'data-sitekey=["\']([^"\']+)["\']', html)
        if m and ("g-recaptcha" in html or "recaptcha" in html):
            return CaptchaType.RECAPTCHAV2, m.group(1)

        # hCaptcha
        m = re.search(r'data-sitekey=["\']([^"\']+)["\']', html)
        if m and "hcaptcha" in html:
            return CaptchaType.HCAPTCHA, m.group(1)

        # Cloudflare Turnstile
        m = re.search(r'data-sitekey=["\']([^"\']+)["\']', html)
        if m and "turnstile" in html:
            return CaptchaType.TURNSTILE, m.group(1)

        return None, None

    async def _solve_anticaptcha(
        self, site_key: str, page_url: str, captcha_type: CaptchaType, **kwargs
    ) -> Optional[str]:
        if self._client is None:
            self._client = httpx.AsyncClient(base_url="https://api.anticaptcha.com", timeout=self.timeout)

        task_type = {
            CaptchaType.RECAPTCHAV2: "NoCaptchaTaskProxyless",
            CaptchaType.RECAPTCHAV3: "RecaptchaV3TaskProxyless",
            CaptchaType.HCAPTCHA: "HCaptchaTaskProxyless",
            CaptchaType.TURNSTILE: "TurnstileTaskProxyless",
        }.get(captcha_type)

        if not task_type:
            return None

        create_payload = {
            "clientKey": self.api_key,
            "task": {
                "type": task_type,
                "websiteURL": page_url,
                "websiteKey": site_key,
            },
        }
        if captcha_type == CaptchaType.RECAPTCHAV3:
            create_payload["task"]["minScore"] = kwargs.get("min_score", 0.3)
            create_payload["task"]["pageAction"] = kwargs.get("action", "verify")

        resp = await self._client.post("createTask", json=create_payload)
        data = resp.json()
        task_id = data.get("taskId")
        if not task_id:
            logger.error(f"Failed to create captcha task: {data}")
            return None

        for _ in range(self.timeout // 3):
            await asyncio.sleep(3)
            result = await self._client.post(
                "getTaskResult",
                json={"clientKey": self.api_key, "taskId": task_id},
            )
            result_data = result.json()
            if result_data.get("status") == "ready":
                return result_data.get("solution", {}).get("gRecaptchaResponse")
            if result_data.get("errorId") and result_data["errorId"] != 0:
                logger.error(f"Captcha error: {result_data}")
                return None

        logger.error("CAPTCHA solve timeout")
        return None

    async def _solve_twocaptcha(
        self, site_key: str, page_url: str, captcha_type: CaptchaType, **kwargs
    ) -> Optional[str]:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.timeout)

        method = {
            CaptchaType.RECAPTCHAV2: "userrecaptcha",
            CaptchaType.HCAPTCHA: "hcaptcha",
            CaptchaType.TURNSTILE: "turnstile",
        }.get(captcha_type, "userrecaptcha")

        params = {
            "key": self.api_key,
            "method": method,
            "googlekey": site_key,
            "pageurl": page_url,
            "json": 1,
        }
        resp = await self._client.get("https://2captcha.com/in.php", params=params)
        data = resp.json()
        if data.get("status") != 1:
            logger.error(f"2Captcha error: {data}")
            return None

        request_id = data.get("request")
        for _ in range(self.timeout // 5):
            await asyncio.sleep(5)
            result = await self._client.get(
                "https://2captcha.com/res.php",
                params={"key": self.api_key, "action": "get", "id": request_id, "json": 1},
            )
            result_data = result.json()
            if result_data.get("status") == 1:
                return result_data.get("request")
            if result_data.get("request") == "ERROR_CAPTCHA_UNSOLVABLE":
                logger.error("CAPTCHA unsolvable")
                return None

        logger.error("2Captcha timeout")
        return None

    async def _solve_capsolver(
        self, site_key: str, page_url: str, captcha_type: CaptchaType, **kwargs
    ) -> Optional[str]:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url="https://api.capsolver.com", timeout=self.timeout
            )

        task_type = {
            CaptchaType.RECAPTCHAV2: "ReCaptchaV2Task",
            CaptchaType.RECAPTCHAV3: "ReCaptchaV3Task",
            CaptchaType.HCAPTCHA: "HCaptchaTask",
            CaptchaType.TURNSTILE: "TurnstileTask",
        }.get(captcha_type)

        if not task_type:
            return None

        payload = {
            "clientKey": self.api_key,
            "task": {
                "type": task_type,
                "websiteURL": page_url,
                "websiteKey": site_key,
            },
        }
        resp = await self._client.post("/createTask", json=payload)
        data = resp.json()
        task_id = data.get("taskId")
        if not task_id:
            logger.error(f"Capsolver error: {data}")
            return None

        for _ in range(self.timeout // 2):
            await asyncio.sleep(2)
            result = await self._client.post(
                "/getTaskResult",
                json={"clientKey": self.api_key, "taskId": task_id},
            )
            result_data = result.json()
            if result_data.get("status") == "ready":
                return result_data.get("solution", {}).get("gRecaptchaResponse")
            if result_data.get("errorId"):
                logger.error(f"Capsolver error: {result_data}")
                return None

        return None

    async def close(self):
        if self._client:
            await self._client.aclose()
