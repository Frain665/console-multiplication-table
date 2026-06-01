"""
Ротация User-Agent с поддержкой различных режимов.
"""

from __future__ import annotations

import random
from itertools import cycle
from pathlib import Path
from typing import Optional

from loguru import logger


DEFAULT_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_2) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (iPad; CPU OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
]


class UserAgentRotator:
    def __init__(
        self,
        enabled: bool = True,
        mode: str = "random",
        user_agents: Optional[list[str]] = None,
        file_path: Optional[str] = None,
    ):
        self.enabled = enabled
        self.mode = mode

        self._agents: list[str] = user_agents or list(DEFAULT_USER_AGENTS)
        if file_path:
            self._load_from_file(file_path)

        self._cycle = cycle(self._agents) if self._agents else cycle(DEFAULT_USER_AGENTS)

        logger.debug(f"UA rotator initialized: {len(self._agents)} agents, mode={mode}")

    def _load_from_file(self, path: str):
        p = Path(path)
        if p.exists():
            for line in p.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    self._agents.append(line)

    def get(self) -> str:
        if not self.enabled:
            return DEFAULT_USER_AGENTS[0]

        if self.mode == "random":
            return random.choice(self._agents)
        elif self.mode == "mobile_only":
            mobile = [a for a in self._agents if "Mobile" in a or "iPhone" in a]
            return random.choice(mobile) if mobile else random.choice(self._agents)
        elif self.mode == "desktop_only":
            desktop = [a for a in self._agents if "Mobile" not in a and "iPhone" not in a]
            return random.choice(desktop) if desktop else random.choice(self._agents)
        else:
            return next(self._cycle)

    def add(self, user_agent: str):
        self._agents.append(user_agent)
