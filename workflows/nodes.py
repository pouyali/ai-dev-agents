"""
Thin LangGraph nodes that wrap tool calls.
Keeps agent files focused on LLM logic.
"""
from __future__ import annotations

from rich.console import Console
from tools.test_runner import run_tests
from tools import github_tools as gh
from workflows.graph import AgentState

console = Console()


def run_tests_node(state: AgentState) -> dict:
    console.print(f"[bold cyan]🧪 Running tests on branch:[/] {state['branch_name']}")
    result = run_tests(state["branch_name"])
    icon = "✅" if result.passed else "❌"
    console.print(f"  {icon} {result.summary}")
    return {
        "test_passed": result.passed,
        "test_output": result.output,
        "log": [f"Tests: {result.summary}"],
    }


def open_pr_node(state: AgentState) -> dict:
    console.print("[bold cyan]📬 Opening Pull Request...[/]")
    test_note = (
        "✅ All tests passed."
        if state.get("test_passed")
        else f"⚠️ Tests did not pass:\n```\n{state.get('test_output', '')[-500:]}\n```"
    )
    body = (
        f"## Summary\n{state['task']}\n\n"
        f"## Changed files\n"
        + "\n".join(f"- `{f}`" for f in state.get("changed_files", []))
        + f"\n\n## Test results\n{test_note}"
    )
    pr = gh.create_pull_request(
        branch=state["branch_name"],
        title=f"feat: {state['task'][:72]}",
        body=body,
    )
    console.print(f"  PR #{pr['number']} → {pr['url']}")
    return {
        "pr_number": pr["number"],
        "pr_url": pr["url"],
        "log": [f"Opened PR #{pr['number']}: {pr['url']}"],
    }


def merge_node(state: AgentState) -> dict:
    from config.settings import AUTO_MERGE
    if not AUTO_MERGE:
        console.print("[yellow]⏭  AUTO_MERGE=false — skipping merge.[/]")
        return {"log": ["Auto-merge disabled, skipping."]}

    console.print(f"[bold green]🔀 Merging PR #{state['pr_number']}...[/]")
    merged = gh.merge_pr(state["pr_number"])
    if merged:
        console.print("  ✅ Merged successfully!")
        return {"log": [f"PR #{state['pr_number']} merged."]}
    else:
        console.print("  ⚠️  Merge failed (maybe checks still running?).")
        return {"log": ["Merge failed."]}
