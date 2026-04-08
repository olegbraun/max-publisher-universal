"""
Логгер для универсального MAX publisher проекта.
"""

from __future__ import annotations

import logging
import sys
from os import makedirs, path

from colorlog import ColoredFormatter

from .config import SETTINGS


def setup_logger() -> logging.Logger:
    """
    Настраивает и возвращает общий логгер приложения.
    """
    try:
        if not path.exists("logs"):
            makedirs("logs")

        logger = logging.getLogger("max_publisher_universal")
        logger.setLevel(getattr(logging, SETTINGS.log_level, logging.INFO))
        logger.handlers.clear()

        console_formatter = ColoredFormatter(
            "%(log_color)s%(asctime)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
            reset=True,
            log_colors={
                "DEBUG": "cyan",
                "INFO": "green",
                "WARNING": "yellow",
                "ERROR": "red",
                "CRITICAL": "red,bg_white",
            },
        )

        file_formatter = logging.Formatter(
            "%(asctime)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)

        file_handler = logging.FileHandler("logs/max-publisher.log", encoding="utf-8")
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)

        return logger
    except Exception as error:
        fallback_logger = logging.getLogger("max_publisher_universal_fallback")
        fallback_logger.setLevel(logging.INFO)
        fallback_logger.handlers.clear()
        fallback_logger.addHandler(logging.StreamHandler(sys.stdout))
        fallback_logger.error(f"Ошибка setup_logger, используется fallback: {error}")
        return fallback_logger


logger = setup_logger()
