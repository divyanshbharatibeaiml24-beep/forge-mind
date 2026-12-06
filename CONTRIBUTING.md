# Contributing to FORGE-MIND

Thanks for your interest in improving FORGE-MIND.

## Development Setup

1. Fork and clone the repository.
2. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   source .venv/Scripts/activate   # Windows (Git Bash); use .venv/bin/activate on macOS/Linux
   pip install -r requirements.txt
   ```
3. Copy the environment template and add your own keys:
   ```bash
   cp .env.example .env
   ```
4. Build or run the frontend:
   ```bash
   cd frontend
   npm install
   npm run dev        # development, proxies /api to :8000
   npm run build      # production build served by FastAPI
   ```

## Before You Commit

- Run the test suite:
  ```bash
  pytest -q
  ```
- Build the frontend (`npm run build`) if you changed UI code.
- Make sure no secrets are staged:
  ```bash
  git diff --cached | grep -i "nvapi-" || echo "no keys staged"
  ```
- Keep `.env` local. Commit only `.env.example` and never replace its placeholder with a real key.

## Pull Requests

- Keep changes focused and describe the motivation in the PR.
- Include tests for new pipeline behavior or API contracts when practical.
- Update the README/API table if you add or change endpoints.
- Do not commit runtime output (`analysis/`, `workspaces/`, `generated_tasks/`, `reports/`, `logs/`).

## Reporting Issues

Include the commit, Python/Node versions, the failing stage, and the relevant log excerpt with secrets removed.
