from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Dict

from ..models import RepositoryRecord, TaskSpec


def _build_dockerfile(repo_rec: RepositoryRecord) -> str:
    if repo_rec.language == "python":
        return f"""# FORGE-MIND Harbor 0.25.x Task Environment
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
COPY . /workspace

# Install repository in editable mode and pytest without external secrets
RUN pip install --no-cache-dir -e . pytest || pip install --no-cache-dir pytest

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
"""
    if repo_rec.language in ("typescript", "javascript"):
        return """FROM node:22-slim

RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /workspace
COPY . /workspace
RUN npm ci || npm install
"""
    return """FROM gcc:14-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends git cmake && rm -rf /var/lib/apt/lists/*
WORKDIR /workspace
COPY . /workspace
"""


def _build_run_tests_sh(repo_rec: RepositoryRecord, feature_test_name: str, reg_files: list[str]) -> str:
    reg_args = " ".join(reg_files) if reg_files else "tests/"
    if repo_rec.language == "python":
        return f"""#!/usr/bin/env bash
set -uo pipefail

echo "[FORGE-MIND] Running feature tests..."
pytest -v --tb=short tests/feature_tests/{feature_test_name}
FEAT_RC=$?

echo "[FORGE-MIND] Running regression tests..."
pytest -v --tb=short {reg_args}
REG_RC=$?

if [ $FEAT_RC -eq 0 ] && [ $REG_RC -eq 0 ]; then
  echo "1.0" > /logs/verifier/reward.txt 2>/dev/null || true
  exit 0
else
  echo "0.0" > /logs/verifier/reward.txt 2>/dev/null || true
  exit 1
fi
"""
    return """#!/usr/bin/env bash
set -euo pipefail
npm test
"""


def _toml_str(val: str) -> str:
    return val.replace("\\", "/").replace('"', '\\"')


def _build_task_toml(repo_rec: RepositoryRecord, task: TaskSpec) -> str:
    safe_title = _toml_str(task.title)
    safe_repo_name = _toml_str(repo_rec.repository_name)
    repo_url = _toml_str(repo_rec.repository_url or f"local://{repo_rec.repository_name}")
    return f"""# Harbor 0.25.x Task Descriptor
version = "0.25"

[task]
id = "{task.task_id}"
name = "{safe_title}"
category = "{task.fingerprint.category.value}"
difficulty = "medium"

[repository]
name = "{safe_repo_name}"
url = "{repo_url}"
language = "{repo_rec.language}"
test_framework = "{repo_rec.test_framework}"
base_commit = "{repo_rec.base_commit}"
provenance_verified = {str(repo_rec.commit_provenance_verified).lower()}

[environment]
dockerfile = "environment/Dockerfile"
workdir = "/workspace"
network_disabled_during_test = true

[verifier]
test_script = "tests/run_tests.sh"
fail_to_pass = "tests/fail_to_pass.json"
pass_to_pass = "tests/pass_to_pass.json"
"""


def build_harbor_package(
    output_root: Path,
    repo_rec: RepositoryRecord,
    task: TaskSpec,
) -> Path:
    """Materialize a complete Harbor 0.25.x task package directory."""
    if not task.proof:
        raise RuntimeError(f"Task {task.task_id} must complete ProofEngine before packaging.")

    pkg_dir = output_root / task.task_id
    if pkg_dir.exists():
        shutil.rmtree(pkg_dir, ignore_errors=True)

    (pkg_dir / "solution").mkdir(parents=True, exist_ok=True)
    (pkg_dir / "tests" / "feature_tests").mkdir(parents=True, exist_ok=True)
    (pkg_dir / "tests" / "regression_tests").mkdir(parents=True, exist_ok=True)
    (pkg_dir / "environment").mkdir(parents=True, exist_ok=True)

    # 1. instruction.md
    (pkg_dir / "instruction.md").write_text(task.instruction_md, encoding="utf-8")

    # 2. solution/reference.patch
    (pkg_dir / "solution" / "reference.patch").write_text(task.proof.reference_patch, encoding="utf-8")

    # 3. tests/feature_tests/<file>
    feat_fname = Path(task.proof.feature_test_file or f"test_forge_{task.task_id}.py").name
    (pkg_dir / "tests" / "feature_tests" / feat_fname).write_text(
        task.proof.feature_test_code, encoding="utf-8"
    )

    # 4. tests/regression_tests/manifest.json (copies or references baseline regression files)
    (pkg_dir / "tests" / "regression_tests" / "manifest.json").write_text(
        json.dumps(
            {
                "base_commit": repo_rec.base_commit,
                "regression_files": task.proof.regression_test_files,
                "regression_test_ids": task.proof.regression_test_names,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # 5. fail_to_pass.json & pass_to_pass.json
    f2p = [
        f"tests/feature_tests/{feat_fname}::{tn}"
        for tn in task.proof.feature_test_names
    ]
    p2p = list(task.proof.regression_test_names) or list(task.proof.regression_test_files)
    (pkg_dir / "tests" / "fail_to_pass.json").write_text(json.dumps(f2p, indent=2), encoding="utf-8")
    (pkg_dir / "tests" / "pass_to_pass.json").write_text(json.dumps(p2p, indent=2), encoding="utf-8")

    # 6. tests/run_tests.sh
    run_sh = _build_run_tests_sh(repo_rec, feat_fname, task.proof.regression_test_files)
    (pkg_dir / "tests" / "run_tests.sh").write_text(run_sh, encoding="utf-8", newline="\n")

    # 7. environment/Dockerfile
    (pkg_dir / "environment" / "Dockerfile").write_text(_build_dockerfile(repo_rec), encoding="utf-8")

    # 8. task.toml
    (pkg_dir / "task.toml").write_text(_build_task_toml(repo_rec, task), encoding="utf-8")

    return pkg_dir
