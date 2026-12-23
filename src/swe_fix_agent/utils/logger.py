"""Logging utility built on top of rich for readable console output."""
from __future__ import annotations

import logging

try:
    from rich.logging import RichHandler

    _HAS_RICH = True
except Exception:  # pragma: no cover
    _HAS_RICH = False


def get_logger(name: str = "swe_fix_agent", level: int = logging.INFO) -> logging.Logger:
    """Return a configured logger. Safe to call multiple times."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(level)
    if _HAS_RICH:
        handler = RichHandler(rich_tracebacks=True, show_path=False, markup=True)
        handler.setFormatter(logging.Formatter("%(message)s", datefmt="[%X]"))
    else:  # pragma: no cover
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(handler)
    logger.propagate = False
    return logger
