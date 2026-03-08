"""
Runs tests in a cloned local copy of the repo and returns results.
The coder agent calls this before opening a PR.
"""
from __future__ import annotations

import subprocess
import tempfile
import os
from dataclasses import dataclass
from git import Repo
from config.settings import GITHUB_REPO, GITHUB_TOKEN, TEST_TIMEOUT_SECONDS


@dataclass
class TestResult:
    passed: bool
    output: str
    summary: str


def run_tests(branch: str) -> TestResult:
    """
    Clone the repo at `branch`, install deps, run pytest, return results.
    """
    repo_url = f"https://{GITHUB_TOKEN}@github.com/{GITHUB_REPO}.git"

    with tempfile.TemporaryDirectory() as tmpdir:
        # Clone & checkout branch
        repo = Repo.clone_from(repo_url, tmpdir, branch=branch)

        # Install dependencies if requirements.txt or pyproject.toml exists
        _install_deps(tmpdir)

        # Run pytest
        result = subprocess.run(
            ["python", "-m", "pytest", "--tb=short", "-q"],
            cwd=tmpdir,
            capture_output=True,
            text=True,
            timeout=TEST_TIMEOUT_SECONDS,
        )

        output = result.stdout + result.stderr
        passed = result.returncode == 0
        summary = _parse_summary(output)

        return TestResult(passed=passed, output=output, summary=summary)


def _install_deps(cwd: str) -> None:
    if os.path.exists(os.path.join(cwd, "requirements.txt")):
        subprocess.run(
            ["pip", "install", "-r", "requirements.txt", "-q"],
            cwd=cwd, capture_output=True, timeout=60,
        )
    elif os.path.exists(os.path.join(cwd, "pyproject.toml")):
        subprocess.run(
            ["pip", "install", ".", "-q"],
            cwd=cwd, capture_output=True, timeout=60,
        )


def _parse_summary(output: str) -> str:
    """Extract the last summary line from pytest output."""
    lines = [l for l in output.splitlines() if l.strip()]
    for line in reversed(lines):
        if "passed" in line or "failed" in line or "error" in line:
            return line.strip()
    return "No test summary found"
