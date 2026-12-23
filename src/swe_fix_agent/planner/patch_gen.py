"""Patch generation: sample candidate fixes and convert them to unified diffs."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from ..indexer.symbol_index import SymbolIndex
from ..llm.client import LLMClient
from ..planner.localizer import LocalizationResult
from ..runner.failure_parser import FailureDiagnosis
from ..utils.git_utils import GitUtils


@dataclass
class CandidatePatch:
    patch_id: int
    diff: str
    changed_files: List[str] = field(default_factory=list)
    reasoning: str = ""
    # Filled after running tests
    test_passed: bool = False
    pass_ratio: float = 0.0
    score: float = 0.0


SYSTEM_PROMPT = (
    "You are a senior software engineer. You fix bugs by returning the COMPLETE "
    "corrected file contents. Preserve all unrelated code, formatting and comments. "
    "Make the smallest change that resolves the issue."
)


class PatchGenerator:
    def __init__(self, index: SymbolIndex, llm: LLMClient):
        self.index = index
        self.llm = llm

    def generate_candidates(
        self,
        issue_text: str,
        localization: LocalizationResult,
        num_candidates: int = 5,
        diagnosis: Optional[FailureDiagnosis] = None,
    ) -> List[CandidatePatch]:
        """Sample N independent fixes in parallel and diff them against originals."""
        tasks = [
            self._build_messages(issue_text, localization, diagnosis, seed=i)
            for i in range(num_candidates)
        ]
        candidates: List[CandidatePatch] = []
        with ThreadPoolExecutor(max_workers=min(num_candidates, 5)) as pool:
            results = list(pool.map(lambda msgs: self._safe_chat(msgs), tasks))

        for i, payload in enumerate(results):
            patch = self._payload_to_patch(i, payload, localization)
            if patch and patch.diff:
                candidates.append(patch)
        return candidates

    # ---- Prompt construction ---------------------------------------

    def _build_messages(
        self,
        issue_text: str,
        localization: LocalizationResult,
        diagnosis: Optional[FailureDiagnosis],
        seed: int,
    ) -> List[dict]:
        user_parts = [
            f"## Bug report\n{issue_text}\n",
            f"## Relevant code\n{localization.context_text}\n",
        ]
        if diagnosis and diagnosis.summary:
            user_parts.append(
                f"## Previous attempt failed\n{diagnosis.summary}\n"
                f"Failed test: {diagnosis.failed_test}\n"
                f"Assertion: expected {diagnosis.expected}, got {diagnosis.actual}\n"
                f"Hint: {diagnosis.repair_hint}\n"
            )
        user_parts.append(
            "## Output\nReturn ONLY JSON with this shape:\n"
            '{"files": [{"path": "relative/path.py", "content": "<full new file>"}], '
            '"reasoning": "<one sentence>"}\n'
            f"You are candidate #{seed + 1}; explore a distinct fix approach."
        )
        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "\n".join(user_parts)},
        ]

    def _safe_chat(self, messages: List[dict]) -> Optional[dict]:
        try:
            return self.llm.chat_json(messages, temperature=0.4 + 0.1, max_tokens=4096)
        except Exception:
            return None

    # ---- Conversion -------------------------------------------------

    def _payload_to_patch(
        self, patch_id: int, payload: Optional[dict], localization: LocalizationResult
    ) -> Optional[CandidatePatch]:
        if not payload or "files" not in payload:
            return None
        diffs: List[str] = []
        changed: List[str] = []
        for item in payload["files"]:
            path = item.get("path", "").strip()
            new_content = item.get("content", "")
            if not path or not new_content:
                continue
            old_content = self._read_file(path)
            if old_content is None:
                continue
            diff = GitUtils.make_unified_diff(path, old_content, new_content)
            if diff.strip():
                diffs.append(diff)
                changed.append(path)
        if not diffs:
            return None
        return CandidatePatch(
            patch_id=patch_id,
            diff="\n".join(diffs),
            changed_files=changed,
            reasoning=payload.get("reasoning", ""),
        )

    def _read_file(self, rel_path: str) -> Optional[str]:
        path = Path(self.index.repo_root) / rel_path
        if not path.exists():
            return None
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
