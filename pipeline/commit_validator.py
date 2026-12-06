from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from git import Repo, InvalidGitRepositoryError

from .models import BaselineTestResult, StageStatus, utc_now_iso


def resolve_full_commit(repo_path: Path, ref: Optional[str] = None) -> Tuple[str, Optional[str], bool]:
    """Resolve branch/tag/commit to a 40-char SHA and check clean tree status."""
    repo = Repo(repo_path)
    if ref:
        repo.git.checkout(ref)
    sha = repo.head.commit.hexsha
    if len(sha) != 40:
        raise ValueError(f"Expected 40-character commit SHA, got: {sha}")
    branch = None
    try:
        if not repo.head.is_detached:
            branch = repo.active_branch.name
    except Exception:
        branch = None
    is_clean = not repo.is_dirty(untracked_files=True)
    return sha, branch, is_clean


def list_branches_and_commits(repo_path: Path, max_commits: int = 20) -> Tuple[List[str], List[Dict[str, str]]]:
    try:
        repo = Repo(repo_path)
        branches: List[str] = []
        for h in repo.heads:
            branches.append(h.name)
        for remote in repo.remotes:
            for ref in remote.refs:
                short = ref.name.split("/", 1)[-1]
                if short != "HEAD" and short not in branches:
                    branches.append(short)
        commits: List[Dict[str, str]] = []
        for c in repo.iter_commits(max_count=max_commits):
            commits.append(
                {
                    "sha": c.hexsha,
                    "short_sha": c.hexsha[:10],
                    "message": c.message.strip().splitlines()[0][:100] if c.message else "",
                    "author": str(c.author),
                    "date": c.committed_datetime.isoformat(),
                }
            )
        return branches, commits
    except (InvalidGitRepositoryError, Exception):
        return [], []


def parse_pytest_summary(output: str, exit_code: int) -> Tuple[int, int, int]:
    """Parse pytest summary line for passed, failed, skipped counts."""
    passed = 0
    failed = 0
    skipped = 0

    m_pass = re.search(r"(\d+)\s+passed", output)
    if m_pass:
        passed = int(m_pass.group(1))
    m_fail = re.search(r"(\d+)\s+failed", output)
    if m_fail:
        failed = int(m_fail.group(1))
    m_err = re.search(r"(\d+)\s+error", output)
    if m_err:
        failed += int(m_err.group(1))
    m_skip = re.search(r"(\d+)\s+skipped", output)
    if m_skip:
        skipped = int(m_skip.group(1))

    # Fallback if pytest printed dots without summary numbers
    if passed == 0 and failed == 0 and exit_code == 0 and "no tests ran" in output.lower():
        return 0, 0, 0
    return passed, failed, skipped


def parse_vitest_summary(output: str) -> Tuple[int, int, int]:
    passed = 0
    failed = 0
    skipped = 0
    m = re.search(r"Tests\s+(?:(\d+)\s+failed\s*\|?\s*)?(?:(\d+)\s+passed)?", output)
    if m:
        if m.group(1):
            failed = int(m.group(1))
        if m.group(2):
            passed = int(m.group(2))
    m_skip = re.search(r"(\d+)\s+skipped", output)
    if m_skip:
        skipped = int(m_skip.group(1))
    return passed, failed, skipped


def run_native_tests(
    repo_path: Path,
    language: str,
    test_framework: str,
    test_targets: Optional[List[str]] = None,
    timeout_seconds: int = 180,
) -> BaselineTestResult:
    """Execute the repository's native test suite and capture real execution evidence."""
    t0 = time.perf_counter()
    env = os.environ.copy()
    # Ensure local src/ and repo root are importable without mutating site-packages unnecessarily
    src_dir = repo_path / "src"
    python_paths = [str(repo_path)]
    if src_dir.is_dir():
        python_paths.insert(0, str(src_dir))
    if env.get("PYTHONPATH"):
        python_paths.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(python_paths)
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    if language == "python" or test_framework == "pytest":
        cmd_parts = [sys.executable, "-m", "pytest", "-v", "--tb=short"]
        if test_targets:
            cmd_parts.extend(test_targets)
        cmd_display = " ".join(["pytest", "-v", "--tb=short"] + (test_targets or []))
    elif language in ("typescript", "javascript") or test_framework in ("vitest", "jest"):
        if test_framework == "vitest":
            cmd_parts = ["npx", "vitest", "run"] + (test_targets or [])
            cmd_display = " ".join(cmd_parts)
        else:
            cmd_parts = ["npm", "test"]
            cmd_display = "npm test"
    elif language == "cpp" or test_framework == "ctest":
        build_dir = repo_path / "build"
        if build_dir.exists():
            cmd_parts = ["ctest", "--test-dir", str(build_dir), "--output-on-failure"]
        else:
            cmd_parts = ["ctest", "--output-on-failure"]
        cmd_display = " ".join(cmd_parts)
    else:
        return BaselineTestResult(
            status=StageStatus.FAILED,
            command="unsupported",
            exit_code=1,
            error_message=f"Unsupported language/test runner: {language}/{test_framework}",
            executed_at=utc_now_iso(),
        )

    try:
        proc = subprocess.run(
            cmd_parts,
            cwd=str(repo_path),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=(os.name == "nt" and cmd_parts[0] in ("npx", "npm")),
        )
        duration = round(time.perf_counter() - t0, 3)
        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if test_framework == "pytest" or language == "python":
            passed, failed, skipped = parse_pytest_summary(combined, proc.returncode)
        elif test_framework in ("vitest", "jest"):
            passed, failed, skipped = parse_vitest_summary(combined)
        else:
            passed = 1 if proc.returncode == 0 else 0
            failed = 0 if proc.returncode == 0 else 1
            skipped = 0

        total = passed + failed + skipped
        status = StageStatus.PASSED if proc.returncode == 0 and total > 0 else StageStatus.FAILED
        err_msg = None
        if proc.returncode == 0 and total == 0:
            err_msg = "Test runner exited 0 but discovered 0 tests."
        elif proc.returncode != 0:
            err_msg = f"Baseline test command exited with code {proc.returncode}"

        return BaselineTestResult(
            status=status,
            command=cmd_display,
            exit_code=proc.returncode,
            passed_count=passed,
            failed_count=failed,
            skipped_count=skipped,
            total_count=total,
            duration_seconds=duration,
            stdout=proc.stdout or "",
            stderr=proc.stderr or "",
            executed_at=utc_now_iso(),
            error_message=err_msg,
        )
    except subprocess.TimeoutExpired as exc:
        duration = round(time.perf_counter() - t0, 3)
        return BaselineTestResult(
            status=StageStatus.FAILED,
            command=cmd_display,
            exit_code=-1,
            duration_seconds=duration,
            stdout=str(exc.stdout or ""),
            stderr=str(exc.stderr or ""),
            executed_at=utc_now_iso(),
            error_message=f"Baseline tests timed out after {timeout_seconds}s",
        )
    except FileNotFoundError as exc:
        duration = round(time.perf_counter() - t0, 3)
        return BaselineTestResult(
            status=StageStatus.FAILED,
            command=cmd_display,
            exit_code=-1,
            duration_seconds=duration,
            executed_at=utc_now_iso(),
            error_message=f"Test runner executable not found: {exc}",
        )
