# 🤖 GitHub AI Agents — LangGraph + Claude

An autonomous GitHub workflow powered by LangGraph and Claude. You describe a task, and agents handle coding, testing, PR creation, code review, and merging.

## Architecture

```
You (prompt)
     │
     ▼
┌─────────────────┐
│  Orchestrator   │  ← LangGraph state machine
└────────┬────────┘
         │
    ┌────┴─────┐
    ▼          ▼
┌────────┐  ┌──────────┐
│ Coder  │  │ Reviewer │
│ Agent  │  │  Agent   │
└────┬───┘  └────┬─────┘
     │           │
     ▼           ▼
  Creates PR   Reviews diff,
  runs tests   posts comments,
               approves/rejects
                    │
                    ▼
               Auto-merge ✅
```

## Agents

| Agent | Responsibility |
|-------|---------------|
| **Coder Agent** | Writes/edits code, runs tests, commits, opens PR |
| **Reviewer Agent** | Reads PR diff, posts inline comments, approves or requests changes |
| **Orchestrator** | Routes between agents, manages retries on review failure |

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp config/.env.example .env
# Fill in your API keys and GitHub token
```

### 3. Run

```bash
# Simple one-shot task
python main.py --task "Add input validation to the login function in auth.py"

# Interactive mode
python main.py --interactive
```

## Workflow

1. You submit a task prompt
2. **Coder Agent** clones repo, creates a feature branch, writes code, runs tests
3. If tests pass → opens a GitHub PR
4. **Reviewer Agent** reads the diff, posts inline review comments
5. If approved → auto-merges to main
6. If changes requested → Coder Agent addresses feedback and updates PR (up to 3 retries)

## Configuration

Edit `config/settings.py` to control:
- Max review retry attempts
- Auto-merge behavior
- Test timeout
- Which branch to target

## Project Structure

```
github-agents/
├── main.py                  # Entry point
├── agents/
│   ├── coder_agent.py       # Coder agent logic
│   ├── reviewer_agent.py    # Reviewer agent logic
│   └── orchestrator.py      # LangGraph workflow definition
├── tools/
│   ├── github_tools.py      # GitHub API wrappers (PyGithub)
│   ├── file_tools.py        # File read/write/edit
│   └── test_runner.py       # Run pytest, capture results
├── workflows/
│   └── graph.py             # LangGraph state graph
├── config/
│   ├── settings.py          # Global settings
│   └── .env.example         # Environment template
└── tests/
    └── test_agents.py       # Unit tests for agents
```
