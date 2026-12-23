"""Structured failure diagnosis from pytest output."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class StackFrame:
    file: str
    line: int
    function: str


@dataclass
class FailureDiagnosis:
    failed_test: str = ""
    failure_type: str = ""  # A: assertion | B: exception | C: syntax/import
    expected: str = ""
    actual: str = ""
    summary: str = ""
    frames: List[StackFrame] = field(default_factory=list)
    repair_hint: str = ""

    def compact(self) -> str:
        return (
            f"type={self.failure_type or '?'} test={self.failed_test} "
            f"expected={self.expected or '?'} actual={self.actual or '?'}"
        )


class FailureParser:
    # Frame lines look like:  File "/path/x.py", line 12, in func
    FRAME_RE = re.compile(r'File "(.+?)", line (\d+)(?:, in (.+))?')
    ASSERT_RE = re.compile(r"assert\s+(.+)")
    EQUAL_RE = re.compile(r"E\s+assert\s+(.+?)\s*==\s*(.+)")

    def parse(self, output: str, failed_test: Optional[str] = None) -> FailureDiagnosis:
        diag = FailureDiagnosis()
        diag.failed_test = failed_test or self._first_failed_test(output)
        diag.frames = self._frames(output)
        diag.expected, diag.actual = self._expected_actual(output)
        diag.failure_type = self._classify(output)
        diag.summary = self._summary(output)
        diag.repair_hint = self._hint(diag)
        return diag

    # ---- Components -------------------------------------------------

    def _first_failed_test(self, output: str) -> str:
        for line in output.splitlines():
            line = line.strip()
            if line.startswith("FAILED"):
                return line.split()[1]
        # Header of a failure block:  _ test_name _
        m = re.search(r"_{3,}\s+([A-Za-z_][\w\[\].-]*)\s+_{3,}", output)
        return m.group(1) if m else ""

    def _frames(self, output: str) -> List[StackFrame]:
        frames: List[StackFrame] = []
        for m in self.FRAME_RE.finditer(output):
            file_path = m.group(1)
            # Skip framework / site-packages frames to reduce noise
            if any(skip in file_path for skip in ("site-packages", "lib/python", "/usr/lib")):
                continue
            frames.append(
                StackFrame(
                    file=file_path,
                    line=int(m.group(2)),
                    function=(m.group(3) or "").strip(),
                )
            )
        return frames[-4:]  # keep the last few user frames

    def _expected_actual(self, output: str) -> tuple[str, str]:
        m = self.EQUAL_RE.search(output)
        if m:
            return m.group(2).strip(), m.group(1).strip()
        # Pytest assertion rewriting shows E  ... lines
        for line in output.splitlines():
            if line.strip().startswith("E") and "!=" in line:
                parts = line[line.find("assert") :].split("!=")
                if len(parts) == 2:
                    return parts[1].strip(), parts[0].replace("assert", "").strip()
        return "", ""

    def _classify(self, output: str) -> str:
        if re.search(r"(SyntaxError|IndentationError|ImportError|ModuleNotFoundError)", output):
            return "C"
        if re.search(r"(Error|Exception):", output):
            return "B"
        if "assert" in output:
            return "A"
        return "A"

    def _summary(self, output: str) -> str:
        error_lines = [
            ln.strip()
            for ln in output.splitlines()
            if ln.strip().startswith("E ") or re.match(r"E\s+\w+Error", ln.strip())
        ]
        return " | ".join(error_lines[-3:])[:400]

    def _hint(self, diag: FailureDiagnosis) -> str:
        if diag.failure_type == "C":
            return "Fix the reported syntax/import error directly; no logic change needed."
        if diag.failure_type == "B":
            return "Add input validation or exception handling around the raising call."
        return "Inspect boundary conditions and the branch feeding the asserted value."
