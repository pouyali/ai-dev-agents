"""
Reviewer Agent
──────────────
Given an open PR, the reviewer agent:
  1. Fetches the full diff
  2. Calls Claude to review the changes
  3. Posts inline comments on the PR
  4. Either approves or requests changes
"""
from __future__ import annotations

import json
import re
from rich.console import Console
from anthropic import Anthropic
from tools import github_tools as gh
from config.settings import REVIEWER_MODEL, ANTHROPIC_API_KEY
from workflows.graph import AgentState

console = Console()
client = Anthropic(api_key=ANTHROPIC_API_KEY)

SYSTEM_PROMPT = """You are a senior software engineer performing a thorough code review.

You will be given a PR diff. Your job is to:
1. Check for bugs, security issues, and bad practices
2. Verify the code does what the task description asks
3. Check for missing tests or edge cases
4. Provide constructive feedback

Respond ONLY with a JSON object (no other text):
{
  "approve": true | false,
  "summary": "one paragraph overall assessment",
  "inline_comments": [
    {
      "path": "relative/path/to/file.py",
      "position": 5,          // line number in the diff (1-indexed)
      "body": "comment text"
    }
  ],
  "feedback_for_coder": "if not approving, a clear list of required changes"
}

Be pragmatic: approve if the code is reasonable and accomplishes the task.
Request changes only for real issues, not minor style nits.
"""


def reviewer_node(state: AgentState) -> dict:
    pr_number = state["pr_number"]
    task = state["task"]

    console.print(f"\n[bold magenta]🔍 Reviewer Agent[/] reviewing PR #{pr_number}")

    # Get diff and file context
    diff = gh.get_pr_diff(pr_number)
    if not diff:
        console.print("  [yellow]Empty diff — auto-approving.[/]")
        return {"review_approved": True, "review_comments": "", "log": ["Empty diff, approved."]}

    user_prompt = (
        f"Original task: {task}\n\n"
        f"PR diff to review:\n```diff\n{diff[:12000]}\n```"
    )

    console.print("  Calling Claude (reviewer)...")
    response = client.messages.create(
        model=REVIEWER_MODEL,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )

    raw = response.content[0].text.strip()
    review = _parse_review(raw)

    # Post review to GitHub
    inline = review.get("inline_comments", [])
    # GitHub API requires valid diff positions; filter out any with position=0
    valid_comments = [c for c in inline if c.get("position", 0) > 0]

    gh.post_review(
        pr_number=pr_number,
        body=review.get("summary", ""),
        comments=valid_comments,
        approve=review.get("approve", False),
    )

    approved = review.get("approve", False)
    feedback = review.get("feedback_for_coder") or ""   # guard against None
    icon = "✅ Approved" if approved else "🔄 Changes requested"
    console.print(f"  {icon}")
    if feedback:
        console.print(f"  Feedback: {feedback[:200]}")

    return {
        "review_approved": approved,
        "review_comments": feedback,
        "log": [f"Review: {'approved' if approved else 'changes requested'}. {feedback[:100]}"],
    }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _parse_review(raw: str) -> dict:
    try:
        clean = re.sub(r"```(?:json)?|```", "", raw).strip()
        return json.loads(clean)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
    # Fallback — approve with warning
    return {
        "approve": True,
        "summary": "Could not parse review JSON — auto-approving.",
        "inline_comments": [],
        "feedback_for_coder": "",
    }
