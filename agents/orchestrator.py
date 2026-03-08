"""
Orchestrator
────────────
The orchestrator is the top-level controller. It:
  1. Receives the user's task prompt
  2. Builds the LangGraph state machine (defined in workflows/graph.py)
  3. Kicks it off with an initial state
  4. Streams progress events to the terminal
  5. Returns the final result

Think of this as the "manager" that hands off work to the Coder and
Reviewer agents and decides what happens next based on their outputs.

The actual routing logic (who runs after who, retry decisions) lives in
workflows/graph.py. This file just owns "start the workflow and report back".

Directory layout reminder:
  agents/
    orchestrator.py   ← YOU ARE HERE — starts & monitors the workflow
    coder_agent.py    ← writes code, creates branches, commits files
    reviewer_agent.py ← reads PR diff, posts comments, approves/rejects
  workflows/
    graph.py          ← LangGraph state machine + routing conditions
    nodes.py          ← thin wrapper nodes (run tests, open PR, merge)
  tools/
    github_tools.py   ← all GitHub API calls (branches, PRs, files, reviews)
    test_runner.py    ← clones repo, runs pytest, returns pass/fail
  config/
    settings.py       ← loads .env, exposes constants
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.live import Live
from rich.spinner import Spinner
from rich.text import Text

from workflows.graph import build_graph, AgentState

console = Console()


@dataclass
class WorkflowResult:
    task: str
    branch: str
    pr_url: Optional[str]
    pr_number: Optional[int]
    tests_passed: bool
    review_approved: bool
    merged: bool
    retries: int
    log: list[str]
    success: bool


def run(task: str) -> WorkflowResult:
    """
    Run the full agent workflow for a given task prompt.
    This is the single function you call from main.py or anywhere else.

    Example:
        result = orchestrator.run("Add a /healthz endpoint to app.py")
        print(result.pr_url)
    """
    console.print(
        Panel(
            f"[bold white]{task}[/]",
            title="[bold blue]🤖 GitHub AI Agents — New Task[/]",
            border_style="blue",
        )
    )

    graph = build_graph()

    initial_state: AgentState = {
        "task": task,
        # Coder will create the branch — starts empty
        "branch_name": "",
        "changed_files": [],
        # Test results — filled by run_tests node
        "test_output": "",
        "test_passed": False,
        # PR — filled by open_pr node
        "pr_number": None,
        "pr_url": None,
        # Reviewer — filled by reviewer node
        "review_approved": False,
        "review_comments": "",
        # Control
        "test_retry_count": 0,
        "review_retry_count": 0,
        "error": None,
        "log": [],
    }

    # Stream events so the user sees progress in real time
    final_state = _stream_graph(graph, initial_state)

    merged = bool(
        final_state.get("review_approved")
        and final_state.get("pr_number")
    )

    result = WorkflowResult(
        task=task,
        branch=final_state.get("branch_name", ""),
        pr_url=final_state.get("pr_url"),
        pr_number=final_state.get("pr_number"),
        tests_passed=final_state.get("test_passed", False),
        review_approved=final_state.get("review_approved", False),
        merged=merged,
        retries=final_state.get("test_retry_count", 0) + final_state.get("review_retry_count", 0),
        log=final_state.get("log", []),
        success=merged,
    )

    _print_summary(result)
    return result


# ── Internal helpers ──────────────────────────────────────────────────────────

def _stream_graph(graph, initial_state: AgentState) -> AgentState:
    """
    Invoke the graph, printing each node name as it executes.
    LangGraph supports .stream() which yields (node_name, output) pairs.
    """
    NODE_LABELS = {
        "coder":     "🤖 Coder Agent — writing code",
        "run_tests": "🧪 Test Runner — running pytest",
        "open_pr":   "📬 Opening Pull Request",
        "reviewer":  "🔍 Reviewer Agent — reviewing diff",
        "merge":     "🔀 Merging PR",
    }

    final_state = initial_state
    # LangGraph .stream() yields {node_name: node_output} dicts, not tuples
    for chunk in graph.stream(initial_state):
        for node_name, node_output in chunk.items():
            label = NODE_LABELS.get(node_name, node_name)
            console.print(f"\n[dim]▶ {label}[/]")
            # Merge output into running state so we always have the latest
            if isinstance(node_output, dict):
                final_state = {**final_state, **node_output}

    return final_state


def _print_summary(result: WorkflowResult) -> None:
    from rich.table import Table

    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="bold cyan", no_wrap=True)
    table.add_column()

    table.add_row("Branch", result.branch or "—")
    table.add_row("PR", result.pr_url or "—")
    table.add_row("Tests", "✅ passed" if result.tests_passed else "❌ failed")
    table.add_row("Review", "✅ approved" if result.review_approved else "🔄 changes requested")
    table.add_row("Merged", "✅ yes" if result.merged else "⏭  no")
    table.add_row("Retries", str(result.retries))

    status = "[bold green]✅ Workflow complete![/]" if result.success else "[bold yellow]⚠️  Workflow finished (check above)[/]"
    console.print()
    console.print(Panel(table, title=status, border_style="green" if result.success else "yellow"))

    if result.log:
        console.print("\n[bold]Activity log:[/]")
        for entry in result.log:
            console.print(f"  [dim]•[/] {entry}")
