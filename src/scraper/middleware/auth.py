"""
Authentication support: form login, session save/load, auth middleware.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from loguru import logger


class FormLoginHandler:
    def __init__(self, storage_dir: str = "data/sessions"):
        self._storage_dir = Path(storage_dir)
        self._storage_dir.mkdir(parents=True, exist_ok=True)

    async def login(
        self,
        url: str,
        username: str,
        password: str,
        form_selectors: dict[str, str] | None = None,
        wait_after_login: float = 3.0,
    ) -> dict[str, Any]:
        selectors = form_selectors or {
            "username": "input[name='username'], input[name='email'], input[type='email']",
            "password": "input[name='password'], input[type='password']",
            "submit": "button[type='submit'], input[type='submit']",
        }

        try:
            from playwright.async_api import async_playwright
        except ImportError:
            logger.error("playwright is required for form login")
            return {}

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()

            try:
                await page.goto(url, wait_until="networkidle", timeout=30000)

                username_sel = selectors.get("username", "input[name='username']")
                await page.wait_for_selector(username_sel, timeout=10000)
                await page.fill(username_sel, username)

                password_sel = selectors.get("password", "input[name='password']")
                await page.wait_for_selector(password_sel, timeout=10000)
                await page.fill(password_sel, password)

                submit_sel = selectors.get("submit", "button[type='submit']")
                await page.click(submit_sel)

                await asyncio.sleep(wait_after_login)

                cookies = await context.cookies()
                cookies_dict = {c["name"]: c["value"] for c in cookies}

                storage_state = await context.storage_state()

                return {
                    "cookies": cookies_dict,
                    "cookies_raw": cookies,
                    "storage_state": storage_state,
                    "current_url": page.url,
                }
            finally:
                await browser.close()

    async def save_session(self, name: str, cookies: dict[str, str], headers: dict[str, str] | None = None):
        path = self._storage_dir / f"{name}.json"
        data = {
            "cookies": cookies,
            "headers": headers or {},
            "created_at": __import__("datetime").datetime.now().isoformat(),
        }
        path.write_text(json.dumps(data, indent=2, default=str))
        logger.info(f"Session saved: {path}")

    async def load_session(self, name: str) -> tuple[dict[str, str], dict[str, str]]:
        path = self._storage_dir / f"{name}.json"
        if not path.exists():
            logger.warning(f"Session not found: {path}")
            return {}, {}
        data = json.loads(path.read_text())
        cookies = data.get("cookies", {})
        headers = data.get("headers", {})
        logger.info(f"Session loaded: {path}")
        return cookies, headers

    async def list_sessions(self) -> list[str]:
        return [f.stem for f in self._storage_dir.glob("*.json") if f.is_file()]


class SessionReplay:
    def __init__(self, storage_dir: str = "data/sessions"):
        self._storage_dir = Path(storage_dir)

    async def apply_to_engine(self, engine: Any, session_name: str):
        handler = FormLoginHandler(str(self._storage_dir))
        cookies, headers = await handler.load_session(session_name)
        if not cookies and not headers:
            logger.warning(f"SessionReplay: empty session '{session_name}'")
            return

        if hasattr(engine, "_client") and engine._client is not None:
            from http.cookiejar import Cookie

            for name, value in cookies.items():
                cookie = Cookie(
                    version=0,
                    name=name,
                    value=value,
                    port=None,
                    port_specified=False,
                    domain="",
                    domain_specified=False,
                    domain_initial_dot=False,
                    path="/",
                    path_specified=True,
                    secure=False,
                    expires=None,
                    discard=True,
                    comment=None,
                    comment_url=None,
                    rest={},
                )
                engine._client.cookies.set_cookie(cookie)

        if hasattr(engine, "_playwright_context") and engine._playwright_context is not None:
            try:
                from playwright.async_api import BrowserContext
                if isinstance(engine._playwright_context, BrowserContext):
                    storage = {"cookies": [{"name": k, "value": v, "domain": "", "path": "/"} for k, v in cookies.items()]}
                    await engine._playwright_context.add_cookies(storage["cookies"])
            except Exception as e:
                logger.warning(f"SessionReplay: failed to set playwright cookies: {e}")

        logger.info(f"SessionReplay: applied session '{session_name}' to engine")

    @staticmethod
    def import_from_browser(browser: str = "chrome", domain_filter: str | None = None) -> dict[str, str]:
        try:
            import browser_cookie3
        except ImportError:
            logger.error("browser_cookie3 not installed. Run: pip install browser-cookie3")
            return {}

        loaders = {
            "chrome": browser_cookie3.chrome,
            "firefox": browser_cookie3.firefox,
            "edge": browser_cookie3.edge,
            "opera": browser_cookie3.opera,
        }

        loader = loaders.get(browser.lower())
        if loader is None:
            logger.error(f"Unsupported browser: {browser}")
            return {}

        cookies: dict[str, str] = {}
        try:
            for c in loader(domain_name=domain_filter):
                if c.value:
                    cookies[c.name] = c.value
        except Exception as e:
            logger.error(f"Failed to import cookies from {browser}: {e}")

        return cookies


class AuthMiddleware:
    def __init__(
        self,
        login_handler: FormLoginHandler | None = None,
        session_replay: SessionReplay | None = None,
        session_name: str = "",
        auto_login: bool = False,
        login_url: str = "",
        credentials: dict[str, str] | None = None,
        form_selectors: dict[str, str] | None = None,
    ):
        self._handler = login_handler or FormLoginHandler()
        self._replay = session_replay or SessionReplay()
        self._session_name = session_name
        self._auto_login = auto_login
        self._login_url = login_url
        self._credentials = credentials or {}
        self._form_selectors = form_selectors
        self._authenticated = False

    async def authenticate(self, engine: Any) -> bool:
        if self._session_name:
            session_cookies, _session_headers = await self._handler.load_session(self._session_name)
            if session_cookies:
                await self._replay.apply_to_engine(engine, self._session_name)
                self._authenticated = True
                logger.info(f"AuthMiddleware: loaded session '{self._session_name}'")
                return True

        if self._auto_login and self._login_url and self._credentials:
            username = self._credentials.get("username", "")
            password = self._credentials.get("password", "")
            if username and password:
                result = await self._handler.login(
                    url=self._login_url,
                    username=username,
                    password=password,
                    form_selectors=self._form_selectors,
                )
                if result.get("cookies"):
                    self._authenticated = True
                    session_name = self._session_name or f"auth_{int(__import__('time').time())}"
                    await self._handler.save_session(
                        session_name,
                        result["cookies"],
                    )
                    await self._replay.apply_to_engine(engine, session_name)
                    logger.info("AuthMiddleware: login successful")
                    return True

        logger.warning("AuthMiddleware: authentication failed")
        return False

    @property
    def is_authenticated(self) -> bool:
        return self._authenticated
