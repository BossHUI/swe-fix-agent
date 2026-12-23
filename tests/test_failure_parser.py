"""Tests for structured pytest failure parsing."""
from __future__ import annotations

import textwrap

from swe_fix_agent.runner.failure_parser import FailureParser
from swe_fix_agent.runner.test_runner import SummaryExtractor


FAILURE_OUTPUT = textwrap.dedent(
    '''
    ============================= test session starts =============================
    FAILED tests/test_calculator.py::test_growth_rate_doubles - assert 50.0 == 100

    ________________________________ test_growth_rate_doubles ______________________

        def test_growth_rate_doubles():
    >       assert growth_rate(50, 100) == 100
    E       assert 50.0 == 100

    tests/test_calculator.py:12: AssertionError
    File "/work/tests/test_calculator.py", line 12, in test_growth_rate_doubles
    File "/work/src/calculator.py", line 18, in growth_rate
    =========================== 1 failed, 4 passed in 0.20s =======================
    '''
).strip()


def test_failed_test_name_extracted():
    diag = FailureParser().parse(FAILURE_OUTPUT)
    assert "test_growth_rate_doubles" in diag.failed_test


def test_expected_and_actual():
    diag = FailureParser().parse(FAILURE_OUTPUT)
    assert diag.expected == "100"
    assert diag.actual == "50.0"


def test_classification_is_assertion():
    diag = FailureParser().parse(FAILURE_OUTPUT)
    assert diag.failure_type == "A"


def test_user_frames_kept_and_site_packages_filtered():
    output = (
        'File "/usr/lib/python3/site-packages/pytest/foo.py", line 1, in x\n'
        'File "/work/src/calculator.py", line 18, in growth_rate\n'
    )
    diag = FailureParser().parse(output)
    files = [f.file for f in diag.frames]
    assert all("site-packages" not in f for f in files)
    assert any("calculator.py" in f for f in files)


def test_exception_classified_as_b():
    output = "E       ZeroDivisionError: division by zero\n1 failed"
    diag = FailureParser().parse(output)
    assert diag.failure_type == "B"


def test_syntax_error_classified_as_c():
    output = "E   SyntaxError: invalid syntax\n1 failed"
    diag = FailureParser().parse(output)
    assert diag.failure_type == "C"


def test_summary_parser_counts():
    total, failed, errors = SummaryExtractor.parse("1 failed, 4 passed in 0.2s")
    assert total == 5
    assert failed == 1
    assert errors == 0
