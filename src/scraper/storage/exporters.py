"""
Экспорт данных в CSV, JSON, Parquet, Excel.
"""

from __future__ import annotations

import csv
import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional

from loguru import logger


class BaseExporter(ABC):
    def __init__(self, output_dir: str = "data/exports"):
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

    @abstractmethod
    def export(self, data: list[dict[str, Any]], filename: str) -> str: ...

    def _get_path(self, filename: str) -> Path:
        return self._output_dir / filename


class CSVExporter(BaseExporter):
    def export(self, data: list[dict[str, Any]], filename: str = "export.csv") -> str:
        if not data:
            logger.warning("No data to export")
            return ""

        if not filename.endswith(".csv"):
            filename += ".csv"

        path = self._get_path(filename)
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0].keys()))
            writer.writeheader()
            writer.writerows(data)

        logger.info(f"Exported {len(data)} rows to {path}")
        return str(path)


class JSONExporter(BaseExporter):
    def __init__(self, output_dir: str = "data/exports", pretty: bool = True):
        super().__init__(output_dir)
        self._pretty = pretty

    def export(self, data: list[dict[str, Any]], filename: str = "export.json") -> str:
        if not data:
            logger.warning("No data to export")
            return ""

        if not filename.endswith(".json"):
            filename += ".json"

        path = self._get_path(filename)
        kwargs = {"indent": 2, "ensure_ascii": False} if self._pretty else {}
        path.write_text(json.dumps(data, **kwargs, default=str))

        logger.info(f"Exported {len(data)} rows to {path}")
        return str(path)

    def export_lines(self, data: list[dict[str, Any]], filename: str = "export.jsonl") -> str:
        if not data:
            return ""

        if not filename.endswith(".jsonl"):
            filename += ".jsonl"

        path = self._get_path(filename)
        with path.open("w", encoding="utf-8") as f:
            for item in data:
                f.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")

        logger.info(f"Exported {len(data)} rows to {path}")
        return str(path)


class ParquetExporter(BaseExporter):
    def export(self, data: list[dict[str, Any]], filename: str = "export.parquet") -> str:
        if not data:
            logger.warning("No data to export")
            return ""

        import polars as pl

        if not filename.endswith(".parquet"):
            filename += ".parquet"

        path = self._get_path(filename)
        df = pl.DataFrame(data)
        df.write_parquet(str(path))

        logger.info(f"Exported {len(data)} rows to {path}")
        return str(path)


class ExcelExporter(BaseExporter):
    def export(self, data: list[dict[str, Any]], filename: str = "export.xlsx") -> str:
        if not data:
            logger.warning("No data to export")
            return ""

        import polars as pl

        if not filename.endswith(".xlsx"):
            filename += ".xlsx"

        path = self._get_path(filename)
        df = pl.DataFrame(data)
        df.write_excel(str(path))

        logger.info(f"Exported {len(data)} rows to {path}")
        return str(path)
