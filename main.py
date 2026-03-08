"""
Entry point — run the agent workflow from CLI.

Usage:
    python main.py --task "Add input validation to auth.py"
    python main.py --interactive
"""
from __future__ import annotations

import typer
from rich.console import Console

app = typer.Typer(add_completion=False)
console = Console()


def _run_workflow(task: str) -> None:
    from agents import orchestrator
    orchestrator.run(task)


@app.command()
def run(
    task: str = typer.Option(None, "--task", "-t", help="Coding task to execute"),
    interactive: bool = typer.Option(False, "--interactive", "-i", help="Prompt for task interactively"),
):
    """Run the GitHub AI agent workflow."""
    if interactive or not task:
        task = typer.prompt("📝 Describe the task for the agents")

    _run_workflow(task)


if __name__ == "__main__":
    app()
