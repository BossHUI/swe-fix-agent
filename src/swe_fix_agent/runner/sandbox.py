"""Optional docker sandbox helpers for isolating untrusted code execution."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Optional


class Sandbox:
    """Light wrapper around the docker CLI; gracefully no-ops when unavailable."""

    def __init__(self, image: str = "python:3.11-slim"):
        self.image = image

    @property
    def available(self) -> bool:
        if not shutil.which("docker"):
            return False
        try:
            subprocess.run(
                ["docker", "info"], capture_output=True, timeout=10, check=False
            )
            return True
        except (subprocess.SubprocessError, FileNotFoundError):
            return False

    def ensure_image(self) -> bool:
        if not self.available:
            return False
        proc = subprocess.run(
            ["docker", "image", "inspect", self.image],
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            pull = subprocess.run(
                ["docker", "pull", self.image], capture_output=True, check=False
            )
            return pull.returncode == 0
        return True

    def run_command(
        self, repo_root: str | Path, command: str, timeout: int = 120
    ) -> subprocess.CompletedProcess:
        return subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--network=none",
                "-v",
                f"{Path(repo_root).resolve()}:/work",
                "-w",
                "/work",
                self.image,
                "sh",
                "-c",
                command,
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
