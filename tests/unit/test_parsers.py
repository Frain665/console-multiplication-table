"""
Тесты парсеров.
"""

from __future__ import annotations

import pytest

from scraper.parsers.html_parser import HTMLParser
from scraper.parsers.json_parser import JSONParser
from scraper.parsers.selectors import Selector


class TestHTMLParser:
    def test_parse_title(self, sample_html):
        parser = HTMLParser(sample_html)
        assert parser.get_text("title") == "Test Page"

    def test_find_element(self, sample_html):
        parser = HTMLParser(sample_html)
        h1 = parser.find("h1")
        assert h1 is not None
        assert h1.get_text() == "Hello World"

    def test_select_css(self, sample_html):
        parser = HTMLParser(sample_html)
        elements = parser.select(".content")
        assert len(elements) == 1
        assert elements[0].get_text() == "This is a test paragraph."

    def test_get_attr(self, sample_html):
        parser = HTMLParser(sample_html)
        src = parser.get_src("img")
        assert src == "image.jpg"

    def test_get_href(self, sample_html):
        parser = HTMLParser(sample_html)
        href = parser.get_href("a")
        assert href == "https://example.com/page2"

    def test_extract_links(self, sample_html):
        parser = HTMLParser(sample_html)
        links = parser.extract_links(base_url="https://example.com")
        assert len(links) == 2
        assert "https://example.com/page2" in links
        assert "https://example.com/relative" in links

    def test_extract_meta(self):
        html = '<html><head><meta name="description" content="Test"></head></html>'
        parser = HTMLParser(html)
        meta = parser.extract_meta()
        assert meta.get("description") == "Test"

    def test_extract_tables(self, sample_html):
        parser = HTMLParser(sample_html)
        tables = parser.extract_tables()
        assert len(tables) == 1
        assert tables[0] == [["A", "B"], ["C", "D"]]

    def test_to_json(self, sample_html):
        parser = HTMLParser(sample_html)
        data = parser.to_json()
        assert data["title"] == "Test Page"
        assert len(data["links"]) == 2


class TestJSONParser:
    def test_parse_json(self, sample_json):
        parser = JSONParser(sample_json)
        assert parser.items() == {"users": [{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}], "total": 2}

    def test_get_nested(self, sample_json):
        parser = JSONParser(sample_json)
        assert parser.get("total") == 2
        assert parser.get("users.0.name") == "Alice"
        assert parser.get("users.1.name") == "Bob"

    def test_get_default(self, sample_json):
        parser = JSONParser(sample_json)
        assert parser.get("nonexistent", "default") == "default"

    def test_get_all(self, sample_json):
        parser = JSONParser(sample_json)
        names = parser.get_all("users.name")
        assert names == ["Alice", "Bob"]

    def test_find(self, sample_json):
        parser = JSONParser(sample_json)
        results = parser.find(lambda x: isinstance(x, dict) and x.get("name") == "Alice")
        assert len(results) == 1
        assert results[0]["id"] == 1

    def test_validate_schema(self, sample_json):
        parser = JSONParser(sample_json)
        errors = parser.validate_schema({"total": int, "users": list})
        assert len(errors) == 0

    def test_validate_schema_errors(self, sample_json):
        parser = JSONParser(sample_json)
        errors = parser.validate_schema({"total": str})
        assert len(errors) > 0


class TestSelector:
    def test_css_selector(self, sample_html):
        sel = Selector(sample_html)
        results = sel.css("h1")
        assert len(results) == 1

    def test_xpath_selector(self, sample_html):
        sel = Selector(sample_html)
        results = sel.xpath("//h1")
        assert len(results) == 1

    def test_extract_text(self, sample_html):
        sel = Selector(sample_html)
        assert "Hello World" in sel.extract_text()

    def test_extract_links(self, sample_html):
        sel = Selector(sample_html)
        links = sel.extract_links()
        assert len(links) == 2

    def test_extract_images(self, sample_html):
        sel = Selector(sample_html)
        images = sel.extract_images()
        assert len(images) == 1
        assert images[0]["src"] == "image.jpg"
