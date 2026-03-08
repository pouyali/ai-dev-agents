import os
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]

# Coder agent — opens branches and PRs
GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]

# Reviewer agent — posts reviews and approvals (different user to avoid 422)
GITHUB_REVIEWER_TOKEN = os.environ.get("GITHUB_REVIEWER_TOKEN") or os.environ["GITHUB_TOKEN"]

GITHUB_REPO = os.environ["GITHUB_REPO"]
GITHUB_BASE_BRANCH = os.getenv("GITHUB_BASE_BRANCH", "main")

MAX_REVIEW_RETRIES = int(os.getenv("MAX_REVIEW_RETRIES", "3"))
AUTO_MERGE = os.getenv("AUTO_MERGE", "true").lower() == "true"
TEST_TIMEOUT_SECONDS = int(os.getenv("TEST_TIMEOUT_SECONDS", "120"))

CODER_MODEL = "claude-sonnet-4-20250514"
REVIEWER_MODEL = "claude-sonnet-4-20250514"
