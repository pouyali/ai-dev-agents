"""
Runs tests in a cloned local copy of the repo and returns results.
The coder agent calls this before opening a PR.

Supports:
  - Python projects (pytest)
  - Node/Next.js projects (npm test / npm run test)
  - No tests found → passes immediately (no false retries)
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
    Clone the repo at `branch`, detect project type, run appropriate tests.
    """
    repo_url = f"https://{GITHUB_TOKEN}@github.com/{GITHUB_REPO}.git"

    with tempfile.TemporaryDirectory() as tmpdir:
        Repo.clone_from(repo_url, tmpdir, branch=branch)

        project_type = _detect_project(tmpdir)

        if project_type == "python":
            return _run_pytest(tmpdir)
        elif project_type == "node":
            return _run_node_tests(tmpdir)
        else:
            return TestResult(
                passed=True,
                output="No test suite detected.",
                summary="✅ No tests to run — skipping",
            )


# ── Project detection ─────────────────────────────────────────────────────────

def _detect_project(cwd: str) -> str:
    """Return 'python', 'node', or 'none'."""
    # Only treat as Python if there are actual test files (not just pyproject.toml,
    # which Next.js/Node projects can also have)
    has_python_tests = (
        os.path.exists(os.path.join(cwd, "pytest.ini"))
        or any(
            f.startswith("test_") or f.endswith("_test.py")
            for _, _, files in os.walk(cwd)
            for f in files
            if f.endswith(".py")
        )
    )
    if has_python_tests:
        return "python"

    has_node_tests = os.path.exists(os.path.join(cwd, "package.json")) and _has_test_script(cwd)
    if has_node_tests:
        return "node"

    return "none"


def _has_test_script(cwd: str) -> bool:
    """Check if package.json has a 'test' script that isn't a placeholder."""
    import json
    try:
        pkg = json.load(open(os.path.join(cwd, "package.json")))
        test_script = pkg.get("scripts", {}).get("test", "")
        # Skip placeholder scripts like "echo 'no tests'"
        return bool(test_script) and "no test" not in test_script.lower() and "echo" not in test_script.lower()
    except Exception:
        return False


# ── Test runners ──────────────────────────────────────────────────────────────

def _run_pytest(cwd: str) -> TestResult:
    _install_python_deps(cwd)
    result = subprocess.run(
        ["python", "-m", "pytest", "--tb=short", "-q"],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=TEST_TIMEOUT_SECONDS,
    )
    output = result.stdout + result.stderr
    passed = result.returncode == 0
    summary = _parse_pytest_summary(output)
    return TestResult(passed=passed, output=output, summary=summary)


def _run_node_tests(cwd: str) -> TestResult:
    # Install deps first
    subprocess.run(["npm", "install"], cwd=cwd, capture_output=True, timeout=120)

    result = subprocess.run(
        ["npm", "test", "--", "--watchAll=false", "--passWithNoTests"],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=TEST_TIMEOUT_SECONDS,
    )
    output = result.stdout + result.stderr
    passed = result.returncode == 0
    summary = "✅ npm test passed" if passed else "❌ npm test failed"
    return TestResult(passed=passed, output=output, summary=summary)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _install_python_deps(cwd: str) -> None:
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


def _parse_pytest_summary(output: str) -> str:
    for line in reversed(output.splitlines()):
        if line.strip() and any(w in line for w in ("passed", "failed", "error")):
            return line.strip()
    return "No test summary found"
