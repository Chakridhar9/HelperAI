"""Structured, privacy-aware logging setup for HelperAI."""

import logging
import sys


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Configure root and application loggers consistently."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        stream=sys.stdout,
        force=True,
    )
    logger = logging.getLogger("helperai")
    logger.setLevel(numeric_level)
    return logger
