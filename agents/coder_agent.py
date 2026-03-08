"""
Coder Agent
───────────
Given a task (and optional reviewer feedback), the coder agent:
  1. Creates a new feature branch on GitHub (first run only)
  2. Lists files in the repo for context
  3. Reads relevant files
  4. Calls Claude to produce file edits
  5. Commits those edits to the feature branch

Branch naming:
  First call  → always creates a new branch: agent/<task-slug>-<uid>
  Retry calls → reuses the same branch (branch_name already in state)
"""
from __future__ import annotations

import json
import re
import uuid
from rich.console import Console
from anthropic import Anthropic
from tools import github_tools as gh
from config.settings import CODER_MODEL, ANTHROPIC_API_KEY
from workflows.graph import AgentState

console = Console()
client = Anthropic(api_key=ANTHROPIC_API_KEY)

SYSTEM_PROMPT = """You are an expert software engineer. You will be given a coding task.

You have access to a GitHub repository. Your job is to:
1. Read the relevant files
2. Make the necessary code changes
3. Return ALL changed files as a JSON array

You MUST respond ONLY with a JSON array of file changes, no other text:
[
  {
    "path": "relative/path/to/file.py",
    "content": "full new content of the file",
    "commit_message": "short commit message for this file"
  }
]

Rules:
- Always return complete file content (not diffs)
- Follow existing code style
- Add docstrings and type hints for new functions
- If creating new files, include them too
"""


def coder_node(state: AgentState) -> dict:
    task = state["task"]
    test_retry_count = state.get("test_retry_count", 0)
    review_retry_count = state.get("review_retry_count", 0)
    review_feedback = state.get("review_comments", "")

    # Determine if this is a fresh run, a test retry, or a review retry
    is_retry = (test_retry_count + review_retry_count) > 0
    attempt = test_retry_count + review_retry_count + 1

    console.print(f"\n[bold blue]🤖 Coder Agent[/] (attempt {attempt})")
    console.print(f"  Task: {task[:80]}...")

    # ── Branch creation ───────────────────────────────────────────────────────
    if is_retry and state.get("branch_name"):
        branch = state["branch_name"]
        console.print(f"  [dim]↩  Reusing branch:[/] {branch}")
    else:
        branch = _make_branch_name(task)
        gh.create_branch(branch)
        console.print(f"  [green]✔  Created new branch:[/] [bold]{branch}[/]")

    # Get repo context
    file_list = gh.list_repo_files(branch=branch)
    context = _build_context(file_list, branch, task)

    # Build prompt
    user_prompt = f"Task: {task}\n\nRepo files:\n{context}"
    if review_feedback:
        user_prompt += f"\n\nReviewer feedback to address:\n{review_feedback}"

    console.print("  Calling Claude (coder)...")
    response = client.messages.create(
        model=CODER_MODEL,
        max_tokens=8096,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )

    raw = response.content[0].text.strip()
    file_changes = _parse_file_changes(raw)

    if not file_changes:
        console.print("  [red]⚠️  No file changes returned by coder.[/]")
        return {
            "branch_name": branch,
            "changed_files": [],
            "test_retry_count": test_retry_count + (1 if not review_feedback else 0),
            "review_retry_count": review_retry_count + (1 if review_feedback else 0),
            "log": ["Coder returned no changes."],
        }

    # Commit each file
    changed_paths = []
    for change in file_changes:
        gh.upsert_file(
            path=change["path"],
            content=change["content"],
            message=change.get("commit_message", f"feat: {task[:50]}"),
            branch=branch,
        )
        changed_paths.append(change["path"])
        console.print(f"  ✏️  {change['path']}")

    # Increment the correct counter based on what triggered this run
    return {
        "branch_name": branch,
        "changed_files": changed_paths,
        "test_retry_count": test_retry_count + (1 if not review_feedback else 0),
        "review_retry_count": review_retry_count + (1 if review_feedback else 0),
        "log": [f"Coder committed {len(changed_paths)} file(s) to {branch}"],
    }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_branch_name(task: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", task.lower())[:40].strip("-")
    uid = uuid.uuid4().hex[:6]
    return f"agent/{slug}-{uid}"


def _build_context(file_list: list[str], branch: str, task: str) -> str:
    readable_exts = {".py", ".js", ".ts", ".jsx", ".tsx", ".json", ".yaml", ".yml", ".md", ".toml", ".cfg", ".css"}
    skip_patterns = {"package-lock", "yarn.lock", "poetry.lock", ".min.", "node_modules"}

    relevant = [
        f for f in file_list
        if any(f.endswith(ext) for ext in readable_exts)
        and not any(p in f for p in skip_patterns)
    ][:20]

    parts = [f"Total files in repo: {len(file_list)}\nReading {len(relevant)} relevant files:\n"]
    for path in relevant:
        content = gh.get_file_content(path, branch=branch)
        if content:
            parts.append(f"\n### {path}\n```\n{content[:3000]}\n```")

    return "\n".join(parts)


def _parse_file_changes(raw: str) -> list[dict]:
    try:
        clean = re.sub(r"```(?:json)?|```", "", raw).strip()
        return json.loads(clean)
    except json.JSONDecodeError:
        match = re.search(r"\[.*\]", raw, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
    return []
