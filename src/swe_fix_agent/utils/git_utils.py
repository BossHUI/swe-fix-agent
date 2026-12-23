"""Git / diff / patch helpers used to apply and score candidate patches."""
from __future__ import annotations

import difflib
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional


class GitUtils:
    def __init__(self, repo_root: str | Path):
        self.root = Path(repo_root).resolve()

    def _run(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            capture_output=True,
            text=True,
            check=check,
        )

    def is_git_repo(self) -> bool:
        try:
            self._run("rev-parse", "--is-inside-work-tree")
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False

    def current_branch(self) -> str:
        return self._run("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()

    def ensure_clean(self) -> bool:
        out = self._run("status", "--porcelain").stdout.strip()
        return out == ""

    def create_branch(self, name: str) -> None:
        self._run("checkout", "-b", name)

    def checkout(self, ref: str) -> None:
        self._run("checkout", ref)

    def stage_all(self) -> None:
        self._run("add", "-A")

    def commit(self, message: str) -> None:
        self._run("commit", "-m", message)

    def diff_unstaged(self) -> str:
        return self._run("diff").stdout

    def diff_cached(self) -> str:
        return self._run("diff", "--cached").stdout

    def reset_hard(self) -> None:
        self._run("reset", "--hard", "HEAD")

    def apply_patch(self, patch_text: str) -> bool:
        """Apply a unified diff via ``git apply``. Returns success."""
        proc = subprocess.run(
            ["git", "-C", str(self.root), "apply", "--whitespace=nowarn", "-"],
            input=patch_text,
            capture_output=True,
            text=True,
        )
        return proc.returncode == 0

    @staticmethod
    def make_unified_diff(old_path: str, old_content: str, new_content: str) -> str:
        """Build a unified diff for a single file without touching git."""
        old_lines = old_content.splitlines(keepends=True)
        new_lines = new_content.splitlines(keepends=True)
        diff = difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=f"a/{old_path}",
            tofile=f"b/{old_path}",
        )
        return "".join(diff)

    @staticmethod
    def similarity(text_a: str, text_b: str) -> float:
        """Return 0..1 similarity between two code strings."""
        return difflib.SequenceMatcher(None, text_a, text_b).ratio()

    @staticmethod
    def changed_files_from_patch(patch_text: str) -> List[str]:
        files: List[str] = []
        for line in patch_text.splitlines():
            if line.startswith("+++ b/"):
                files.append(line[len("+++ b/") :])
        return files

    @staticmethod
    def git_available() -> bool:
        return shutil.which("git") is not None
