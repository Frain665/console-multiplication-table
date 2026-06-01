"""
XPath и CSS селекторы с использованием parsel.
"""

from __future__ import annotations

from typing import Any, Optional

from parsel import Selector as ParselSelector


class Selector:
    def __init__(self, text: str, root: Optional["Selector"] = None):
        self._sel = ParselSelector(text=text)
        self._root = root

    @classmethod
    def from_response(cls, response_text: str) -> "Selector":
        return cls(response_text)

    def xpath(self, query: str, **kwargs) -> list["Selector"]:
        results = self._sel.xpath(query, **kwargs)
        return [self._wrap(r) for r in results]

    def css(self, query: str) -> list["Selector"]:
        results = self._sel.css(query)
        return [self._wrap(r) for r in results]

    def re(self, regex: str) -> list[str]:
        return self._sel.re(regex)

    def re_first(self, regex: str, default: Optional[str] = None) -> Optional[str]:
        results = self._sel.re(regex)
        return results[0] if results else default

    def get(self) -> Optional[str]:
        return self._sel.get()

    def get_all(self) -> list[str]:
        return self._sel.getall()

    def attrs(self) -> dict[str, str]:
        return self._sel.attrib

    def extract_links(self, base_url: str = "") -> list[dict[str, str]]:
        links = []
        for a in self.css("a[href]"):
            href = a.attrs().get("href", "")
            text = a.get() or ""
            links.append({"href": href, "text": text.strip(), "base_url": base_url})
        return links

    def extract_images(self, base_url: str = "") -> list[dict[str, str]]:
        images = []
        for img in self.css("img[src]"):
            src = img.attrs().get("src", "")
            alt = img.attrs().get("alt", "")
            images.append({"src": src, "alt": alt, "base_url": base_url})
        return images

    def extract_text(self, separator: str = " ") -> str:
        texts = []
        for el in self.css("::text"):
            t = el.get()
            if t and t.strip():
                texts.append(t.strip())
        return separator.join(texts)

    def _wrap(self, sel: ParselSelector) -> "Selector":
        result = Selector.__new__(Selector)
        result._sel = sel
        result._root = self._root or self
        return result
