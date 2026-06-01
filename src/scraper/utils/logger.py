"""
Логирование с loguru.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from loguru import logger


def setup_logger(
    level: str = "INFO",
    format: str = "json",
    file_path: Optional[str] = None,
    rotation: str = "100 MB",
    retention: str = "30 days",
):
    logger.remove()

    if format == "json":
        log_format = (
            '{{"time":"{time:YYYY-MM-DD HH:mm:ss.SSS}",'
            '"level":"{level}",'
            '"module":"{module}",'
            '"function":"{function}",'
            '"line":{line},'
            '"message":"{message}"}'
        )
    else:
        log_format = (
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        )

    logger.add(
        sys.stdout,
        format=log_format,
        level=level.upper(),
        colorize=True,
    )

    if file_path:
        log_dir = Path(file_path).parent
        log_dir.mkdir(parents=True, exist_ok=True)
        logger.add(
            file_path,
            format=log_format,
            level=level.upper(),
            rotation=rotation,
            retention=retention,
            compression="gz",
        )

    logger.debug(f"Logger initialized: level={level}, format={format}")


def get_logger():
    return logger
