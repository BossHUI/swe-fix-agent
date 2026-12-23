"""Tests for the calculator module. The growth_rate test fails before the fix."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.calculator import average, growth_rate, is_positive  # noqa: E402


def test_average_basic():
    assert average([2, 4, 6]) == 4


def test_average_empty():
    assert average([]) == 0.0


def test_growth_rate_doubles():
    # Growing from 50 to 100 is a 100% increase.
    assert growth_rate(50, 100) == 100


def test_growth_rate_quarter():
    # Growing from 80 to 100 is a 25% increase.
    assert growth_rate(80, 100) == 25


def test_is_positive():
    assert is_positive(3)
    assert not is_positive(-1)
