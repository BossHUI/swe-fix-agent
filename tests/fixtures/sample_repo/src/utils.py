"""Small math helpers used by the calculator module."""
from __future__ import annotations

from typing import Optional


def safe_divide(numerator: float, denominator: float, default: Optional[float] = 0.0) -> float:
    """Divide two numbers, returning ``default`` when the denominator is zero."""
    if denominator == 0:
        return default if default is not None else 0.0
    return numerator / denominator


def clamp(value: float, low: float, high: float) -> float:
    """Constrain ``value`` to the inclusive range [low, high]."""
    if low > high:
        raise ValueError("low must not exceed high")
    if value < low:
        return low
    if value > high:
        return high
    return value
