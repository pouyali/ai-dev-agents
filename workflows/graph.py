"""
LangGraph workflow — defines the state machine connecting all agents.

State transitions:
  START → coder → test → [tests_failed → coder (retry)] → open_pr
        → reviewer → [changes_requested → coder (retry)] → merge → END
"""
from __future__ import annotations

from typing import Annotated, TypedDict, Optional
from langgraph.graph import StateGraph, START, END
import operator


# ── Shared state passed between all nodes ─────────────────────────────────────

class AgentState(TypedDict):
    # Input
    task: str                          # Original user prompt

    # Coder outputs
    branch_name: str
    changed_files: list[str]           # Paths written by coder
    test_output: str
    test_passed: bool

    # PR
    pr_number: Optional[int]
    pr_url: Optional[str]

    # Reviewer outputs
    review_approved: bool
    review_comments: str               # Human-readable summary

    # Control
    retry_count: int
    error: Optional[str]
    log: Annotated[list[str], operator.add]   # Append-only log


# ── Build the graph ────────────────────────────────────────────────────────────

def build_graph():
    from agents.coder_agent import coder_node
    from agents.reviewer_agent import reviewer_node
    from workflows.nodes import run_tests_node, open_pr_node, merge_node

    g = StateGraph(AgentState)

    # Register nodes
    g.add_node("coder", coder_node)
    g.add_node("run_tests", run_tests_node)
    g.add_node("open_pr", open_pr_node)
    g.add_node("reviewer", reviewer_node)
    g.add_node("merge", merge_node)

    # Edges
    g.add_edge(START, "coder")
    g.add_edge("coder", "run_tests")

    g.add_conditional_edges(
        "run_tests",
        _route_after_tests,
        {"retry": "coder", "open_pr": "open_pr"},
    )

    g.add_edge("open_pr", "reviewer")

    g.add_conditional_edges(
        "reviewer",
        _route_after_review,
        {"retry": "coder", "merge": "merge", "fail": END},
    )

    g.add_edge("merge", END)

    return g.compile()


# ── Routing functions ─────────────────────────────────────────────────────────

def _route_after_tests(state: AgentState) -> str:
    from config.settings import MAX_REVIEW_RETRIES
    if state["test_passed"]:
        return "open_pr"
    if state["retry_count"] >= MAX_REVIEW_RETRIES:
        return "open_pr"   # open anyway, reviewer will catch it
    return "retry"


def _route_after_review(state: AgentState) -> str:
    from config.settings import MAX_REVIEW_RETRIES
    if state["review_approved"]:
        return "merge"
    if state["retry_count"] >= MAX_REVIEW_RETRIES:
        return "fail"
    return "retry"
