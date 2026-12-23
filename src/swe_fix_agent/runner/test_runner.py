"""Test runner: execute pytest locally or inside a docker sandbox."""
from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from ..utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class TestResult:
    passed: bool
    total: int = 0
    failures: int = 0
    errors: int = 0
    pass_ratio: float = 0.0
    stdout: str = ""
    failed_tests: List[str] = field(default_factory=list)
    duration: float = 0.0


class TestRunner:
    def __init__(
        self,
        repo_root: str | Path,
        framework: str = "pytest",
        use_docker: bool = False,
        docker_image: str = "python:3.11-slim",
        timeout: int = 120,
        extra_args: str = "-x -q",
    ):
        self.repo_root = Path(repo_root).resolve()
        self.framework = framework
        self.use_docker = use_docker
        self.docker_image = docker_image
        self.timeout = timeout
        self.extra_args = extra_args

    def run(self, test_targets: Optional[List[str]] = None) -> TestResult:
        if self.use_docker:
            return self._run_docker(test_targets)
        return self._run_local(test_targets)

    def _command(self, test_targets: Optional[List[str]]) -> List[str]:
        targets = test_targets or []
        args = self.extra_args.split() if self.extra_args else []
        return [sys.executable, "-m", "pytest", *args, "--tb=short", *targets]

    def _run_local(self, test_targets: Optional[List[str]]) -> TestResult:
        cmd = self._command(test_targets)
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
            return self._build_result(proc.stdout + "\n" + proc.stderr)
        except subprocess.TimeoutExpired:
            return TestResult(passed=False, stdout=f"Timeout after {self.timeout}s")
        except FileNotFoundError as exc:
            return TestResult(passed=False, stdout=f"pytest not found: {exc}")

    def _run_docker(self, test_targets: Optional[List[str]]) -> TestResult:
        targets = " ".join(test_targets or [])
        inner = f"python -m pytest {self.extra_args} --tb=short {targets}"
        cmd = [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{self.repo_root}:/work",
            "-w",
            "/work",
            self.docker_image,
            "sh",
            "-c",
            inner,
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout)
            return self._build_result(proc.stdout + "\n" + proc.stderr)
        except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
            return TestResult(passed=False, stdout=f"docker run failed: {exc}")

    @staticmethod
    def _build_result(output: str) -> TestResult:
        failed_tests = FailureTestExtractor.collect(output)
        total, failed, errors = SummaryExtractor.parse(output)
        passed = failed == 0 and errors == 0 and total > 0 and "passed" in output
        pass_ratio = (total - failed - errors) / total if total else 0.0
        return TestResult(
            passed=passed,
            total=total,
            failures=failed,
            errors=errors,
            pass_ratio=pass_ratio,
            stdout=output,
            failed_tests=failed_tests,
        )


class FailureTestExtractor:
    @staticmethod
    def collect(output: str) -> List[str]:
        names: List[str] = []
        for line in output.splitlines():
            line = line.strip()
            if line.startswith("FAILED"):
                names.append(line.split()[1])
        return names


class SummaryExtractor:
    """Parse the trailing pytest summary line, e.g. '5 passed, 2 failed in 1.2s'."""

    @staticmethod
    def parse(output: str) -> tuple[int, int, int]:
        import re

        total = failed = errors = 0
        # Scan from the end; the summary is the last line mentioning counts.
        for line in reversed(output.splitlines()):
            line = line.strip()
            counts = {}
            for kind in ("passed", "failed", "error"):
                m = re.search(rf"(\d+)\s+{kind}", line)
                if m:
                    counts[kind] = int(m.group(1))
            if not counts:
                continue
            total = sum(counts.values())
            failed = counts.get("failed", 0)
            errors = counts.get("error", 0)
            break
        return total, failed, errors
