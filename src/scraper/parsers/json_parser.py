"""
Парсер JSON / JSON Lines.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Generator, Optional

import orjson


class JSONParser:
    def __init__(self, data: Optional[str] = None):
        self._data: Any = None
        if data:
            self.load(data)

    def load(self, data: str):
        self._data = orjson.loads(data)

    def load_file(self, path: str):
        self._data = orjson.loads(Path(path).read_bytes())

    def get(self, key: str, default: Any = None) -> Any:
        if self._data is None:
            return default
        parts = key.split(".")
        current = self._data
        for part in parts:
            if isinstance(current, dict):
                current = current.get(part)
            elif isinstance(current, list) and part.isdigit():
                idx = int(part)
                current = current[idx] if idx < len(current) else None
            else:
                return default
        return current if current is not None else default

    def get_all(self, key: str) -> list[Any]:
        results = []
        self._traverse(self._data, key.split("."), 0, results)
        return results

    def _traverse(self, data: Any, parts: list[str], depth: int, results: list[Any]):
        if depth == len(parts):
            results.append(data)
            return
        part = parts[depth]
        if isinstance(data, dict):
            if part in data:
                self._traverse(data[part], parts, depth + 1, results)
        elif isinstance(data, list):
            for item in data:
                self._traverse(item, parts, depth + 1, results)

    def find(self, predicate: callable) -> list[Any]:
        results = []
        self._find_recursive(self._data, predicate, results)
        return results

    def _find_recursive(self, data: Any, predicate: callable, results: list[Any]):
        if predicate(data):
            results.append(data)
        if isinstance(data, dict):
            for v in data.values():
                self._find_recursive(v, predicate, results)
        elif isinstance(data, list):
            for item in data:
                self._find_recursive(item, predicate, results)

    def validate_schema(self, schema: dict[str, type]) -> list[str]:
        errors = []
        self._validate(self._data, schema, "", errors)
        return errors

    def _validate(self, data: Any, schema: dict[str, type], path: str, errors: list[str]):
        if not isinstance(data, dict):
            errors.append(f"{path}: expected dict, got {type(data).__name__}")
            return
        for key, expected_type in schema.items():
            full_path = f"{path}.{key}" if path else key
            if key not in data:
                errors.append(f"{full_path}: missing")
            elif not isinstance(data[key], expected_type):
                errors.append(
                    f"{full_path}: expected {expected_type.__name__}, "
                    f"got {type(data[key]).__name__}"
                )

    def items(self) -> Any:
        return self._data

    def __getitem__(self, key: str) -> Any:
        return self.get(key)

    def __iter__(self):
        if isinstance(self._data, list):
            return iter(self._data)
        return iter([self._data])
