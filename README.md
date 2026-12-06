# FORGE-MIND

> **Discover the feature. Engineer the challenge. Prove the solution.**

FORGE-MIND is an autonomous, repository-aware **software engineering task factory** and validation command center (Harbor Track 1 — Coding Task Factory). It analyzes a real repository at a verified base commit, maps its architecture, discovers practical novel features, enforces behavioral diversity, synthesizes isolated reference patches and tests, proves them with AST mutation testing, and packages five tasks for Harbor NOP/ORACLE validation — all through a React command center or a CLI.

---

## Table of Contents

- [What It Does](#what-it-does)
- [Pipeline Stages](#pipeline-stages)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Requirements](#requirements)
- [Quick Start](#quick-start)
- [Configuration](#configuration)
- [Running the CLI](#running-the-cli)
- [API Reference](#api-reference)
- [Generated Artifacts](#generated-artifacts)
- [Testing](#testing)
- [Security Notes](#security-notes)
- [Troubleshooting](#troubleshooting)
- [License](#license)

---

## What It Does

Given a GitHub repository (or a local path / uploaded ZIP), FORGE-MIND:

1. Pins a verified 40-character base commit and validates the native test baseline.
2. Builds **RepoDNA** — an AST-level map of packages, extension points, behavior inventory, and dependency graph.
3. Discovers **NeedFinder** candidates (practical, repo-native feature ideas) and ranks them by usefulness, novelty, feasibility, testability, and regression safety.
4. Runs a **Novelty Validator** to reject duplicates/implausible ideas and keeps a clean candidate pool.
5. Enforces **BehaviorSpace** diversity across configuration, state lifecycle, composition/interaction, data transformation, and policy/control dimensions.
6. Generates **ProofEngine** artifacts for exactly five tasks: an isolated reference patch, feature tests, regression tests, and AST mutation proofs.
7. Validates each package in **TrustGate** (Harbor 0.25.x layout, NOP expects reward 0, ORACLE expects reward 1) and produces a release gate.
8. Exports an **evidence bundle** (JSON + PDF) with KPIs, hashes, logs, and the release decision.

The LLM is used for feature synthesis and patch/test generation when `NVIDIA_API_KEY` is configured; every stage has a deterministic fallback so the pipeline still completes offline.

## Pipeline Stages

| # | Stage | Module | Output |
|---|-------|--------|--------|
| 1 | Repository & baseline | `pipeline/repository_manager.py` | Pinned commit, baseline test result |
| 2 | RepoDNA | `pipeline/repodna/` | Architecture map, extension points, dependency graph |
| 3 | NeedFinder | `pipeline/needfinder/feature_discovery.py` | Ranked feature candidates |
| 4 | Novelty | `pipeline/needfinder/novelty_checker.py` | Verified / uncertain / duplicate classification |
| 5 | BehaviorSpace | `pipeline/behaviorspace/` | Five diverse, low-similarity tasks |
| 6 | ProofEngine | `pipeline/proofengine/` | Reference patch, feature & regression tests, mutation score |
| 7 | TrustGate | `pipeline/trustgate/` | Harbor package, NOP & ORACLE rewards, package checks |
| 8 | Reporting | `pipeline/reporting/` | Evidence JSON + PDF, release gate |

## Architecture

```
┌────────────────────────────────────────────────────────────────┐
│  React Command Center (Vite + TypeScript + Tailwind + Plotly)  │
│  Repo Manager · RepoDNA · NeedFinder · Novelty · BehaviorSpace │
│  ProofEngine · TrustGate · Packages & Reports · Settings       │
└───────────────────────────────┬────────────────────────────────┘
                                │ REST + SSE (/api/*)
┌───────────────────────────────▼────────────────────────────────┐
│                    FastAPI backend (backend/app.py)            │
│   Background orchestration thread · SSE event stream · state   │
└───────────────────────────────┬────────────────────────────────┘
                                │
┌───────────────────────────────▼────────────────────────────────┐
│                        FORGE-MIND pipeline                      │
│  RepositoryManager → RepoDNA → NeedFinder → Novelty →          │
│  BehaviorSpace → ProofEngine → TrustGate → Reporting            │
│                                                                 │
│  NVIDIA NIM client (optional, with deterministic fallbacks)     │
│  Isolated git worktrees · pytest · AST mutation · Harbor zip    │
└────────────────────────────────────────────────────────────────┘
```

## Project Structure

```
.
├── backend/
│   └── app.py                  # FastAPI app: REST API, SSE, static UI serving
├── pipeline/
│   ├── main.py                 # CLI entry point (`python -m pipeline.main`)
│   ├── repository_manager.py   # Clone / ZIP / local load, baseline validation
│   ├── llm_client.py           # NVIDIA NIM client (chat + strict JSON)
│   ├── state_store.py          # Thread-safe state, persistence, event bus
│   ├── models.py               # Pydantic domain models
│   ├── sample_repo.py          # Built-in sample repo generator
│   ├── repodna/                # AST parser, dependency graph, behavior inventory
│   ├── needfinder/             # Feature discovery, feasibility, novelty
│   ├── behaviorspace/          # Diversity fingerprinting & task selection
│   ├── proofengine/            # Patches, tests, mutations, worktrees
│   ├── trustgate/              # Harbor packages and isolated validation
│   └── reporting/              # KPIs, evidence bundle, PDF report
├── config/
│   ├── settings.yaml           # Approved repositories, paths, NVIDIA defaults
│   └── generation_config.yaml  # Scoring weights, diversity, mutation limits
├── frontend/
│   ├── src/                    # React views and shared UI
│   ├── index.html
│   ├── vite.config.ts          # Dev proxy /api -> 127.0.0.1:8000
│   └── package.json
├── tests/                      # Pytest API & end-to-end pipeline tests
├── requirements.txt
├── .env.example                # Safe template (no secrets)
└── README.md
```

Runtime directories (`analysis/`, `workspaces/`, `generated_tasks/`, `reports/`, `logs/`) are created automatically and are gitignored.

## Requirements

- **Python** 3.11+ (tested on 3.12)
- **Node.js** 18+ and npm
- **Git** on `PATH`
- Optional: **Docker** + **Harbor CLI 0.25.x** for native `harbor run` validation (TrustGate falls back to real isolated local NOP/ORACLE runs when unavailable)
- Optional: an **NVIDIA API key** for LLM-backed synthesis

## Quick Start

### 1. Backend

```bash
python -m venv .venv
# Windows (Git Bash):
source .venv/Scripts/activate
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt

cp .env.example .env        # then edit .env and set NVIDIA_API_KEY
uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

### 2. Frontend

Development (hot reload on port 5173, proxies API to 8000):

```bash
cd frontend
npm install
npm run dev
```

Production build served by FastAPI at `http://127.0.0.1:8000`:

```bash
cd frontend
npm install
npm run build
```

### 3. Run the prototype

1. Open `http://127.0.0.1:8000` (or `http://127.0.0.1:5173` in dev mode).
2. In **Repo Manager**, click **Load Sample Repo** (or clone a GitHub repository / upload a ZIP).
3. Run **Baseline**, then use **Run Full Pipeline** (or step through RepoDNA → NeedFinder → Novelty → BehaviorSpace → ProofEngine → TrustGate).
4. Inspect packages and download the evidence bundle from **Packages & Reports**.

The built-in sample repository lets you exercise the full flow without network access or an external repo.

## Configuration

Environment variables are loaded from `.env` at the project root:

| Variable | Default | Description |
|----------|---------|-------------|
| `NVIDIA_API_KEY` | *(empty)* | NVIDIA NIM API key. Leave empty for deterministic-only mode. |
| `NVIDIA_BASE_URL` | `https://integrate.api.nvidia.com/v1` | OpenAI-compatible chat endpoint. |
| `NVIDIA_MODEL` | `nvidia/nemotron-3.5-bolt-e4b` | Model ID used for synthesis. |
| `FORGE_MIND_WORKSPACE_DIR` | `./workspaces` | Isolated worktrees and checkouts. |
| `FORGE_MIND_OUTPUT_DIR` | `./generated_tasks` | Harbor task packages. |
| `FORGE_MIND_REPORTS_DIR` | `./reports` | Evidence JSON/PDF output. |
| `FORGE_MIND_LOGS_DIR` | `./logs` | Stage and validation logs. |

The NVIDIA model catalog changes over time. If you see `HTTP 410 ... reached its end of life`, list models available to your key and set `NVIDIA_MODEL` to a current one:

```bash
curl -s https://integrate.api.nvidia.com/v1/models \
  -H "Authorization: Bearer $NVIDIA_API_KEY" | python -m json.tool
```

You can also change the model at runtime from the **Settings** panel in the UI. Note: the built-in connection test uses a 16-token reply, so some reasoning models report a false negative there while still working for full generations.

## Running the CLI

```bash
python -m pipeline.main \
  --repository https://github.com/pallets/click \
  --commit main \
  --tasks 5 \
  --output generated_tasks
```

Flags:

| Flag | Description |
|------|-------------|
| `--repository` | GitHub URL, `owner/repo`, or local git path (required) |
| `--commit` | Branch, tag, or commit SHA (default: remote HEAD) |
| `--tasks` | Number of tasks, 5 for Track 1 (default: 5) |
| `--output` | Output directory for Harbor packages |
| `--no-llm` | Deterministic-only mode (no NVIDIA calls) |

## API Reference

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/api/health` | System health, repo state, NVIDIA & Docker/Harbor status |
| GET | `/api/state` | Full pipeline state and KPIs |
| GET | `/api/events/stream` | SSE live event stream |
| POST | `/api/repo/clone` | Clone a GitHub repo or load a local git path |
| POST | `/api/repo/upload-zip` | Upload a repository ZIP |
| POST | `/api/repo/load-sample` | Load the built-in sample repo |
| POST | `/api/repo/checkout` | Switch base commit/branch |
| POST | `/api/repo/baseline` | Run the native baseline test suite |
| GET | `/api/repo/file` | Read a file from the loaded repo |
| POST | `/api/repodna/run` | Build RepoDNA |
| POST | `/api/needfinder/run` | Discover feature candidates |
| POST | `/api/needfinder/rescore` | Re-rank with custom weights |
| POST | `/api/novelty/run` | Run novelty validation |
| POST | `/api/novelty/override` | Manually override a candidate's novelty status |
| POST | `/api/behaviorspace/run` | Select five diverse tasks |
| POST | `/api/proofengine/run` | Build all five proofs |
| POST | `/api/proofengine/run/{task_id}` | Build/rebuild one proof |
| POST | `/api/proofengine/update/{task_id}` | Apply a manual patch/test and re-verify |
| POST | `/api/trustgate/run` | Validate all packages |
| POST | `/api/trustgate/run/{task_id}` | Validate one package |
| POST | `/api/pipeline/run-all` | Run the full pipeline in the background |
| GET | `/api/packages/{task_id}/files` | List package files |
| GET | `/api/packages/{task_id}/file` | Read a package file |
| GET | `/api/packages/{task_id}/download` | Download one task package |
| GET | `/api/packages/download-all` | Download all packages as ZIP |
| GET | `/api/reports/evidence` | Evidence bundle JSON |
| GET | `/api/reports/download/json` | Download evidence JSON |
| GET | `/api/reports/download/pdf` | Download PDF report |
| GET/POST | `/api/settings/nvidia` | Read/update NVIDIA settings |
| POST | `/api/settings/nvidia/test` | Test the NVIDIA connection |
| POST | `/api/settings/reset` | Reset pipeline state |

Example:

```bash
curl -X POST http://127.0.0.1:8000/api/repo/load-sample
curl -X POST http://127.0.0.1:8000/api/repo/baseline
curl -X POST http://127.0.0.1:8000/api/pipeline/run-all \
  -H "Content-Type: application/json" \
  -d '{"use_llm": true, "run_mutations": true}'
```

## Generated Artifacts

```
generated_tasks/task_00N/
├── task.yaml / task.toml     # Harbor task manifest
├── instruction.md            # Task specification
├── solution/reference.patch  # Isolated reference implementation
├── tests/                    # Feature + regression tests
└── environment/              # Runtime definition
```

Also written:

- `analysis/` — RepoDNA report, candidate pool, patches, `pipeline_state.json`
- `workspaces/` — isolated fresh checkouts and per-task worktrees
- `logs/` — baseline, mutation, and TrustGate NOP/ORACLE logs
- `reports/evidence_report.json` and the generated PDF

Release gate checks include: verified 40-char base commit with a clean tree, passing baseline suite, exactly five distinct tasks, passing proofs, package completeness, and NOP/ORACLE reward expectations.

## Testing

```bash
pytest -q
```

- `tests/test_api_endpoints.py` — health/state/settings API contracts
- `tests/test_forge_mind_pipeline.py` — full end-to-end pipeline against a sample repo in deterministic mode

## Security Notes

- **Never commit `.env`.** It is gitignored. Commit only `.env.example` with a placeholder key.
- The API key stays server-side; the UI only receives a masked value and an in-memory configured flag.
- Generated task folders, logs, and Dockerfiles must not contain API keys.
- If a key was ever committed or shared, revoke it in the NVIDIA console and issue a new one.
- The backend binds to `127.0.0.1` by default; do not expose it publicly without authentication and TLS.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `HTTP 410 ... reached its end of life` | The configured model was retired; set `NVIDIA_MODEL` to a current model from `/v1/models`. |
| `NVIDIA_API_KEY is not set` | Create `.env` from `.env.example` and set the key, then restart the backend. |
| Connection test fails with a `NoneType` error | Known limitation of the 16-token health probe on some reasoning models; full generations still work. |
| TrustGate reports Docker/Harbor unavailable | Optional. TrustGate then runs real isolated NOP/ORACLE validation via the repo's own test framework. |
| Frontend shows 404 at `:8000` | Run `npm run build` in `frontend/` so `frontend/dist` exists, or use `npm run dev` on `:5173`. |
| Baseline stage fails | Ensure the repository's native tests pass at the selected commit and the required toolchain is installed. |

## License

Released under the [MIT License](LICENSE).
