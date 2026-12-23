"""End-to-end demo against the bundled (buggy) sample repository.

Run from the project root after installing dependencies:

    python examples/demo.py

Set LLM_API_KEY (and optionally LLM_BASE_URL / LLM_MODEL) first.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from swe_fix_agent.agent import FixAgent  # noqa: E402
from swe_fix_agent.utils.config import load_config  # noqa: E402


SAMPLE_REPO = ROOT / "tests" / "fixtures" / "sample_repo"

ISSUE = (
    "growth_rate returns the wrong percentage. growth_rate(50, 100) should be "
    "100 (a 100% increase) but it returns 50. The percentage growth must be "
    "computed relative to the old value, not the new value."
)


def main() -> int:
    config = load_config()
    agent = FixAgent(str(SAMPLE_REPO), config)
    report = agent.fix(
        ISSUE,
        hint_files=["src/calculator.py"],
        hint_symbols=["growth_rate"],
        apply=True,
    )
    print(report.summary())
    if report.best_patch:
        print("\n--- winning patch ---")
        print(report.best_patch.diff)
    return 0 if report.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
