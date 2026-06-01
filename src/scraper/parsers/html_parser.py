"""
Парсер HTML с BeautifulSoup + lxml.
"""

from __future__ import annotations

from typing import Any, Optional

from bs4 import BeautifulSoup, Tag


class HTMLParser:
    def __init__(self, html: str, parser: str = "lxml"):
        self._soup = BeautifulSoup(html, parser)

    def find(self, selector: str, **kwargs) -> Optional[Tag]:
        return self._soup.find(selector, **kwargs)

    def find_all(self, selector: str, **kwargs) -> list[Tag]:
        return self._soup.find_all(selector, **kwargs)

    def select_one(self, css_selector: str) -> Optional[Tag]:
        return self._soup.select_one(css_selector)

    def select(self, css_selector: str) -> list[Tag]:
        return self._soup.select(css_selector)

    def get_text(self, selector: str, separator: str = " ", strip: bool = True) -> Optional[str]:
        el = self._soup.select_one(selector)
        if el is None:
            return None
        text = el.get_text(separator=separator)
        return text.strip() if strip else text

    def get_attr(self, selector: str, attr: str) -> Optional[str]:
        el = self._soup.select_one(selector)
        if el is None:
            return None
        value = el.get(attr)
        return str(value) if value else None

    def get_href(self, selector: str) -> Optional[str]:
        return self.get_attr(selector, "href")

    def get_src(self, selector: str) -> Optional[str]:
        return self.get_attr(selector, "src")

    def extract_links(self, base_url: Optional[str] = None) -> list[str]:
        links = []
        for a in self._soup.find_all("a", href=True):
            href = a["href"]
            if base_url and href.startswith("/"):
                href = base_url.rstrip("/") + href
            links.append(href)
        return links

    def extract_meta(self) -> dict[str, str]:
        meta = {}
        for tag in self._soup.find_all("meta"):
            name = tag.get("name") or tag.get("property") or ""
            content = tag.get("content", "")
            if name and content:
                meta[name] = content
        return meta

    def extract_tables(self) -> list[list[list[str]]]:
        tables = []
        for table in self._soup.find_all("table"):
            rows = []
            for tr in table.find_all("tr"):
                cells = [td.get_text(strip=True) for td in tr.find_all(["td", "th"])]
                if cells:
                    rows.append(cells)
            if rows:
                tables.append(rows)
        return tables

    def to_json(self) -> dict[str, Any]:
        return {
            "title": self.get_text("title"),
            "meta": self.extract_meta(),
            "links": self.extract_links(),
            "text": self._soup.get_text(separator=" ", strip=True),
        }

    @property
    def soup(self) -> BeautifulSoup:
        return self._soup
