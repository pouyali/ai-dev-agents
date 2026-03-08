"""
GitHub API helpers used by both agents.

Two clients:
  _coder_client()    — uses GITHUB_TOKEN       (opens branches, commits, PRs)
  _reviewer_client() — uses GITHUB_REVIEWER_TOKEN (posts reviews, approves)

Using separate tokens avoids GitHub's 422 "can't approve your own PR" error.
"""
from __future__ import annotations

from typing import Optional
from github import Github, GithubException
from config.settings import (
    GITHUB_TOKEN,
    GITHUB_REVIEWER_TOKEN,
    GITHUB_REPO,
    GITHUB_BASE_BRANCH,
    AUTO_MERGE,
)


def _coder_client() -> Github:
    return Github(GITHUB_TOKEN)


def _reviewer_client() -> Github:
    return Github(GITHUB_REVIEWER_TOKEN)


def get_repo():
    return _coder_client().get_repo(GITHUB_REPO)


def _reviewer_repo():
    return _reviewer_client().get_repo(GITHUB_REPO)


# ── Branch helpers ────────────────────────────────────────────────────────────

def create_branch(branch_name: str) -> str:
    repo = get_repo()
    base_sha = repo.get_branch(GITHUB_BASE_BRANCH).commit.sha
    repo.create_git_ref(ref=f"refs/heads/{branch_name}", sha=base_sha)
    return branch_name


def branch_exists(branch_name: str) -> bool:
    repo = get_repo()
    try:
        repo.get_branch(branch_name)
        return True
    except GithubException:
        return False


# ── File helpers ──────────────────────────────────────────────────────────────

def get_file_content(path: str, branch: str = GITHUB_BASE_BRANCH) -> Optional[str]:
    repo = get_repo()
    try:
        content = repo.get_contents(path, ref=branch)
        return content.decoded_content.decode("utf-8")
    except GithubException:
        return None


def upsert_file(path: str, content: str, message: str, branch: str) -> None:
    repo = get_repo()
    try:
        existing = repo.get_contents(path, ref=branch)
        repo.update_file(path, message, content, existing.sha, branch=branch)
    except GithubException:
        repo.create_file(path, message, content, branch=branch)


def list_repo_files(branch: str = GITHUB_BASE_BRANCH, path: str = "") -> list[str]:
    repo = get_repo()
    files = []
    try:
        contents = repo.get_contents(path, ref=branch)
        while contents:
            item = contents.pop(0)
            if item.type == "dir":
                contents.extend(repo.get_contents(item.path, ref=branch))
            else:
                files.append(item.path)
    except GithubException:
        pass
    return files


# ── PR helpers ────────────────────────────────────────────────────────────────

def create_pull_request(branch: str, title: str, body: str) -> dict:
    """Create a PR, or return the existing one if already open for this branch."""
    repo = get_repo()

    # Check if a PR already exists for this branch
    existing = list(repo.get_pulls(state="open", head=f"{repo.owner.login}:{branch}"))
    if existing:
        pr = existing[0]
        # Update the body with latest info
        pr.edit(body=body)
        return {"number": pr.number, "url": pr.html_url, "node_id": pr.node_id}

    pr = repo.create_pull(
        title=title,
        body=body,
        head=branch,
        base=GITHUB_BASE_BRANCH,
    )
    return {"number": pr.number, "url": pr.html_url, "node_id": pr.node_id}


def get_pr_diff(pr_number: int) -> str:
    repo = get_repo()
    pr = repo.get_pull(pr_number)
    diff_parts = []
    for f in pr.get_files():
        diff_parts.append(f"--- {f.filename}\n{f.patch or '(binary)'}")
    return "\n\n".join(diff_parts)


def get_pr_files(pr_number: int) -> list[dict]:
    repo = get_repo()
    pr = repo.get_pull(pr_number)
    return [
        {"filename": f.filename, "patch": f.patch or "", "status": f.status}
        for f in pr.get_files()
    ]


def post_review(pr_number: int, body: str, comments: list[dict], approve: bool) -> None:
    """
    Post a review using the REVIEWER token (different user than the coder).
    This allows proper APPROVE / REQUEST_CHANGES events without a 422 error.
    """
    repo = _reviewer_repo()
    pr = repo.get_pull(pr_number)

    if approve:
        pr.create_review(body=body, event="APPROVE", comments=[])
    else:
        # Embed inline feedback in the body — avoids diff position issues
        if comments:
            notes = "\n".join(
                f"- `{c.get('path', '')}`: {c.get('body', '')}"
                for c in comments
            )
            body += f"\n\n**Inline feedback:**\n{notes}"
        pr.create_review(body=body, event="REQUEST_CHANGES", comments=[])


def post_comment(pr_number: int, body: str) -> None:
    repo = _reviewer_repo()
    pr = repo.get_pull(pr_number)
    pr.create_issue_comment(body)


def merge_pr(pr_number: int) -> bool:
    """Merge using the coder token (repo owner)."""
    if not AUTO_MERGE:
        return False
    repo = get_repo()
    pr = repo.get_pull(pr_number)
    result = pr.merge(merge_method="squash")
    return result.merged


def get_pr_reviews(pr_number: int) -> list[dict]:
    repo = get_repo()
    pr = repo.get_pull(pr_number)
    return [
        {"state": r.state, "body": r.body, "user": r.user.login}
        for r in pr.get_reviews()
    ]
