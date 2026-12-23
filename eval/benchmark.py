"""Benchmark harness: run a set of bug tasks and aggregate success metrics.

Each task is a dict with: name, repo, issue, hint_files, hint_symbols.
The runner reports end-to-end fix rate, mean iterations and token usage.

Usage:
    python eval/benchmark.py
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from swe_fix_agent.agent import FixAgent  # noqa: E402
from swe_fix_agent.utils.config import load_config  # noqa: E402


@dataclass
class Task:
    name: str
    repo: str
    issue: str
    hint_files: List[str] = field(default_factory=list)
    hint_symbols: List[str] = field(default_factory=list)


def default_tasks() -> List[Task]:
    sample = str(ROOT / "tests" / "fixtures" / "sample_repo")
    return [
        Task(
            name="growth_rate_wrong_denominator",
            repo=sample,
            issue=(
                "growth_rate(50, 100) returns 50 but should return 100. "
                "Percentage growth must be relative to the old value."
            ),
            hint_files=["src/calculator.py"],
            hint_symbols=["growth_rate"],
        )
    ]


def run(tasks: List[Task]) -> Dict:
    config = load_config()
    results = []
    for task in tasks:
        agent = FixAgent(task.repo, config)
        report = agent.fix(
            task.issue,
            hint_files=task.hint_files or None,
            hint_symbols=task.hint_symbols or None,
            apply=False,
        )
        results.append(
            {
                "name": task.name,
                "success": report.success,
                "iterations": report.iterations,
                "candidates": report.candidates_tested,
                "tokens": agent.llm.usage.total_tokens,
                "pass_ratio": (
                    report.best_patch.pass_ratio if report.best_patch else 0.0
                ),
            }
        )

    n = len(results)
    successes = sum(1 for r in results if r["success"])
    summary = {
        "tasks": n,
        "resolved": successes,
        "fix_rate": successes / n if n else 0.0,
        "mean_iterations": (
            sum(r["iterations"] for r in results) / n if n else 0.0
        ),
        "mean_tokens": sum(r["tokens"] for r in results) / n if n else 0.0,
        "results": results,
    }
    return summary


def main() -> int:
    summary = run(default_tasks())
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
