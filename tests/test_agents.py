"""
Basic unit tests for agent utilities.
Run with: pytest tests/ -v
"""
import pytest
from unittest.mock import patch, MagicMock


# ── Coder agent ───────────────────────────────────────────────────────────────

def test_parse_file_changes_valid_json():
    from agents.coder_agent import _parse_file_changes
    raw = '[{"path": "foo.py", "content": "print(1)", "commit_message": "add foo"}]'
    result = _parse_file_changes(raw)
    assert len(result) == 1
    assert result[0]["path"] == "foo.py"


def test_parse_file_changes_markdown_fenced():
    from agents.coder_agent import _parse_file_changes
    raw = '```json\n[{"path": "bar.py", "content": "x=1", "commit_message": "bar"}]\n```'
    result = _parse_file_changes(raw)
    assert result[0]["path"] == "bar.py"


def test_parse_file_changes_invalid_returns_empty():
    from agents.coder_agent import _parse_file_changes
    result = _parse_file_changes("not json at all")
    assert result == []


def test_make_branch_name_slug():
    from agents.coder_agent import _make_branch_name
    name = _make_branch_name("Add input validation to auth.py")
    assert name.startswith("agent/")
    assert " " not in name
    assert len(name) < 60


# ── Reviewer agent ────────────────────────────────────────────────────────────

def test_parse_review_valid():
    from agents.reviewer_agent import _parse_review
    raw = '{"approve": true, "summary": "LGTM", "inline_comments": [], "feedback_for_coder": ""}'
    result = _parse_review(raw)
    assert result["approve"] is True


def test_parse_review_fallback_on_bad_json():
    from agents.reviewer_agent import _parse_review
    result = _parse_review("I cannot parse this")
    assert "approve" in result   # fallback always returns approve key


# ── Routing ───────────────────────────────────────────────────────────────────

def test_route_after_tests_passes():
    from workflows.graph import _route_after_tests
    state = {"test_passed": True, "retry_count": 0}
    assert _route_after_tests(state) == "open_pr"


def test_route_after_tests_fails_and_retries():
    from workflows.graph import _route_after_tests
    state = {"test_passed": False, "retry_count": 0}
    assert _route_after_tests(state) == "retry"


def test_route_after_tests_max_retries_opens_pr():
    from workflows.graph import _route_after_tests
    state = {"test_passed": False, "retry_count": 3}
    assert _route_after_tests(state) == "open_pr"


def test_route_after_review_approved():
    from workflows.graph import _route_after_review
    state = {"review_approved": True, "retry_count": 0}
    assert _route_after_review(state) == "merge"


def test_route_after_review_requests_changes():
    from workflows.graph import _route_after_review
    state = {"review_approved": False, "retry_count": 1}
    assert _route_after_review(state) == "retry"


def test_route_after_review_max_retries_fails():
    from workflows.graph import _route_after_review
    state = {"review_approved": False, "retry_count": 3}
    assert _route_after_review(state) == "fail"
