"""Calculator operations built on top of the utils helpers.

NOTE: This module intentionally contains a bug for use in tests/demos.
"""
from __future__ import annotations

from typing import List

from .utils import safe_divide


def average(numbers: List[float]) -> float:
    """Return the mean of ``numbers``; the mean of an empty list is 0.0."""
    if not numbers:
        return 0.0
    return safe_divide(sum(numbers), len(numbers))


def growth_rate(old_value: float, new_value: float) -> float:
    """Percentage growth from ``old_value`` to ``new_value``.

    Correct formula: (new - old) / old * 100.
    BUG: divides by new_value instead of old_value.
    """
    return safe_divide(new_value - old_value, new_value) * 100


def is_positive(number: float) -> bool:
    """Return True when ``number`` is strictly greater than zero."""
    return number > 0
