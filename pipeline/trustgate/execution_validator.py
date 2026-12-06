from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import List, Optional, Tuple

from ..commit_validator import run_native_tests
from ..models import (
    NoveltyStatus,
    PackageCheckItem,
    ReleaseGateStatus,
    StageStatus,
    TaskSpec,
    TrustGateTaskResult,
    ValidationPassResult,
    utc_now_iso,
)
from ..proofengine.worktree_utils import create_clean_checkout
from ..state_store import StateStore
from .harbor_builder import build_harbor_package
from .package_validator import validate_package_completeness


def check_docker_and_harbor() -> Tuple[bool, str, bool, Optional[str], str]:
    """Probe real Docker daemon and Harbor CLI availability on the host."""
    docker_ok = False
    docker_detail = "Not available"
    try:
        proc = subprocess.run(["docker", "info"], capture_output=True, text=True, timeout=6)
        if proc.returncode == 0:
            docker_ok = True
            docker_detail = "Docker daemon reachable"
        else:
            err = (proc.stderr or proc.stdout or "").strip().splitlines()
            docker_detail = err[-1][:120] if err else f"Docker exit {proc.returncode}"
    except Exception as exc:
        docker_detail = f"Docker check error: {type(exc).__name__}"

    harbor_ok = False
    harbor_ver: Optional[str] = None
    harbor_detail = "Harbor CLI not installed"
    if shutil.which("harbor"):
        try:
            proc = subprocess.run(["harbor", "--version"], capture_output=True, text=True, timeout=6)
            if proc.returncode == 0:
                harbor_ok = True
                harbor_ver = (proc.stdout or proc.stderr).strip()[:60]
                harbor_detail = f"Harbor {harbor_ver}"
            else:
                harbor_detail = f"Harbor CLI error (exit {proc.returncode})"
        except Exception as exc:
            harbor_detail = f"Harbor probe error: {exc}"

    return docker_ok, docker_detail, harbor_ok, harbor_ver, harbor_detail


def _run_harbor_cli(pkg_dir: Path, agent: str, out_dir: Path) -> Optional[ValidationPassResult]:
    """Run real `harbor run` if Harbor CLI and Docker daemon are available."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["harbor", "run", "-p", str(pkg_dir), "-a", agent, "-k", "1", "-o", str(out_dir), "--no-delete", "-y"]
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        dur = round(time.perf_counter() - t0, 3)
        logs = f"Command: {' '.join(cmd)}\nExit Code: {proc.returncode}\n\n{proc.stdout}\n{proc.stderr}"
        expected = 0.0 if agent == "nop" else 1.0
        reward: Optional[float] = None
        for rfile in out_dir.rglob("reward.txt"):
            try:
                reward = float(rfile.read_text(encoding="utf-8").strip())
                break
            except Exception:
                pass
        return ValidationPassResult(
            mode=agent,
            execution_backend="harbor_docker",
            expected_reward=expected,
            actual_reward=reward,
            reward_matched=(reward == expected),
            environment_status="passed" if proc.returncode == 0 else "failed",
            exit_code=proc.returncode,
            duration_seconds=dur,
            logs=logs,
            executed_at=utc_now_iso(),
        )
    except Exception:
        return None


def _run_isolated_worktree_validation(
    repo_path: Path,
    base_commit: str,
    pkg_dir: Path,
    task: TaskSpec,
    mode: str,  # "nop" or "oracle"
    scratch_root: Path,
    language: str,
    test_framework: str,
) -> ValidationPassResult:
    """Execute genuine NOP (no patch) or ORACLE (with patch) against fresh checkout of base_commit."""
    t0 = time.perf_counter()
    expected_reward = 0.0 if mode == "nop" else 1.0
    wt_dir = scratch_root / f"tg_{task.task_id}_{mode}"

    try:
        create_clean_checkout(repo_path, base_commit, wt_dir)
        log_lines = [
            f"[TRUSTGATE] Mode={mode.upper()} | Task={task.task_id} | Base={base_commit}",
            f"[TRUSTGATE] Fresh clean checkout created at {wt_dir}",
        ]

        if mode == "oracle":
            patch_file = pkg_dir / "solution" / "reference.patch"
            proc_apply = subprocess.run(
                ["git", "apply", str(patch_file)],
                cwd=str(wt_dir),
                capture_output=True,
                text=True,
                timeout=30,
            )
            log_lines.append(f"[GIT APPLY] exit={proc_apply.returncode}")
            if proc_apply.returncode != 0:
                dur = round(time.perf_counter() - t0, 3)
                log_lines.append(proc_apply.stderr or proc_apply.stdout)
                return ValidationPassResult(
                    mode=mode,
                    execution_backend="isolated_worktree",
                    expected_reward=expected_reward,
                    actual_reward=None,
                    reward_matched=False,
                    environment_status="patch_apply_failed",
                    exit_code=proc_apply.returncode,
                    duration_seconds=dur,
                    logs="\n".join(log_lines),
                    executed_at=utc_now_iso(),
                )
            log_lines.append("[GIT APPLY] Reference patch applied cleanly.")

        # Copy feature tests from Harbor package tests/feature_tests/ into checkout tests/
        feat_src_dir = pkg_dir / "tests" / "feature_tests"
        copied_feat_rels: List[str] = []
        for f in feat_src_dir.glob("*"):
            if f.is_file():
                dest_f = wt_dir / "tests" / f.name
                dest_f.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dest_f)
                copied_feat_rels.append(f"tests/{f.name}")

        # 1. Run feature tests
        feat_run = run_native_tests(
            wt_dir,
            language=language,
            test_framework=test_framework,
            test_targets=copied_feat_rels,
            timeout_seconds=90,
        )
        log_lines.append(f"\n=== FEATURE TESTS ({feat_run.command}) ===")
        log_lines.append(f"Exit={feat_run.exit_code}, Passed={feat_run.passed_count}, Failed={feat_run.failed_count}")
        log_lines.append(feat_run.stdout)
        if feat_run.stderr:
            log_lines.append(feat_run.stderr)

        # 2. Run regression tests
        reg_targets = task.proof.regression_test_files if task.proof and task.proof.regression_test_files else None
        reg_run = run_native_tests(
            wt_dir,
            language=language,
            test_framework=test_framework,
            test_targets=reg_targets,
            timeout_seconds=120,
        )
        log_lines.append(f"\n=== REGRESSION TESTS ({reg_run.command}) ===")
        log_lines.append(f"Exit={reg_run.exit_code}, Passed={reg_run.passed_count}, Failed={reg_run.failed_count}")
        log_lines.append(reg_run.stdout)
        if reg_run.stderr:
            log_lines.append(reg_run.stderr)

        dur = round(time.perf_counter() - t0, 3)

        # Compute authentic Harbor reward semantics
        feat_absent_failure = (feat_run.exit_code != 0)
        reg_passed = (reg_run.exit_code == 0 and reg_run.failed_count == 0)

        if mode == "nop":
            # Reward is 0.0 only if feature tests failed as expected AND regression tests passed without crash
            if feat_absent_failure and reg_passed:
                actual_reward = 0.0
                env_status = "passed"
                matched = True
            elif not feat_absent_failure:
                actual_reward = 1.0  # Feature unexpectedly passed without patch!
                env_status = "unexpected_nop_pass"
                matched = False
            else:
                actual_reward = None  # Regression crash / environmental failure
                env_status = "regression_failure"
                matched = False
            feat_failed_count = max(feat_run.failed_count, 1 if feat_run.exit_code != 0 else 0)
        else:
            if feat_run.exit_code == 0 and feat_run.passed_count > 0 and reg_passed:
                actual_reward = 1.0
                env_status = "passed"
                matched = True
            else:
                actual_reward = 0.0
                env_status = "failed"
                matched = False
            feat_failed_count = feat_run.failed_count

        return ValidationPassResult(
            mode=mode,
            execution_backend="isolated_worktree",
            expected_reward=expected_reward,
            actual_reward=actual_reward,
            reward_matched=matched,
            feature_tests_passed=feat_run.passed_count,
            feature_tests_failed=feat_failed_count,
            feature_failure_reason_verified=(mode == "nop" and feat_absent_failure and reg_passed),
            regression_tests_passed=reg_run.passed_count,
            regression_tests_failed=reg_run.failed_count,
            environment_status=env_status,
            exit_code=0 if matched else 1,
            duration_seconds=dur,
            logs="\n".join(log_lines),
            executed_at=utc_now_iso(),
        )
    finally:
        shutil.rmtree(wt_dir, ignore_errors=True)


class TrustGateValidator:
    """Packages all 5 tasks into Harbor 0.25.x layout and executes NOP & ORACLE validation."""

    def __init__(self, store: StateStore):
        self.store = store

    def evaluate_release_gate(self) -> ReleaseGateStatus:
        st = self.store.state
        gates: List[PackageCheckItem] = []

        repo_ok = bool(st.repository and len(st.repository.base_commit) == 40 and st.repository.working_tree_clean)
        gates.append(
            PackageCheckItem(
                name="Verified 40-char Base Commit & Clean Tree",
                passed=repo_ok,
                detail=(
                    f"{st.repository.repository_name} @ {st.repository.base_commit}"
                    if repo_ok and st.repository
                    else "Repository or 40-char base commit missing"
                ),
            )
        )

        base_ok = bool(st.repository and st.repository.baseline.status == StageStatus.PASSED)
        gates.append(
            PackageCheckItem(
                name="Baseline Native Test Suite Passed",
                passed=base_ok,
                detail=(
                    f"{st.repository.baseline.passed_count}/{st.repository.baseline.total_count} passed"
                    if base_ok and st.repository
                    else "Baseline suite not passed"
                ),
            )
        )

        tasks_ok = len(st.tasks) == 5
        gates.append(
            PackageCheckItem(
                name="Exactly 5 Distinct Tasks Generated",
                passed=tasks_ok,
                detail=f"{len(st.tasks)}/5 tasks generated",
            )
        )

        novelty_ok = tasks_ok and all(t.fingerprint.novelty_status != NoveltyStatus.DUPLICATE for t in st.tasks)
        gates.append(
            PackageCheckItem(
                name="Novelty Evidence Verified (No Duplicates)",
                passed=novelty_ok,
                detail="All 5 tasks passed novelty gate" if novelty_ok else "Missing or duplicate task novelty",
            )
        )

        div_ok = bool(st.behaviorspace and st.behaviorspace.all_distinct_passed and len(st.tasks) == 5)
        gates.append(
            PackageCheckItem(
                name="Five-Dimension Diversity Gate",
                passed=div_ok,
                detail=(
                    f"Mean diversity {st.behaviorspace.mean_diversity:.2f}"
                    if st.behaviorspace
                    else "Diversity report missing"
                ),
            )
        )

        pkg_ok = tasks_ok and all(t.trustgate and t.trustgate.package_complete for t in st.tasks)
        gates.append(
            PackageCheckItem(
                name="Harbor 0.25.x Package Completeness (5/5)",
                passed=pkg_ok,
                detail=f"{sum(1 for t in st.tasks if t.trustgate and t.trustgate.package_complete)}/5 complete",
            )
        )

        nop_ok = tasks_ok and all(
            t.trustgate and t.trustgate.nop.reward_matched and t.trustgate.nop.actual_reward == 0.0
            for t in st.tasks
        )
        gates.append(
            PackageCheckItem(
                name="NOP Validation (Reward 0.0, Feature Fail + Regression Pass)",
                passed=nop_ok,
                detail=f"{sum(1 for t in st.tasks if t.trustgate and t.trustgate.nop.reward_matched)}/5 NOP passed",
            )
        )

        oracle_ok = tasks_ok and all(
            t.trustgate and t.trustgate.oracle.reward_matched and t.trustgate.oracle.actual_reward == 1.0
            for t in st.tasks
        )
        gates.append(
            PackageCheckItem(
                name="ORACLE Validation (Reward 1.0, Feature + Regression Pass)",
                passed=oracle_ok,
                detail=f"{sum(1 for t in st.tasks if t.trustgate and t.trustgate.oracle.reward_matched)}/5 ORACLE passed",
            )
        )

        ready = all(g.passed for g in gates)
        rg = ReleaseGateStatus(ready_for_release=ready, gates=gates)
        st.release_gate = rg
        self.store.save()
        return rg

    def validate_task(self, task_id: str) -> TrustGateTaskResult:
        repo_rec = self.store.state.repository
        if not repo_rec:
            raise RuntimeError("No repository loaded.")
        task = next((t for t in self.store.state.tasks if t.task_id == task_id), None)
        if not task or not task.proof:
            raise RuntimeError(f"Task '{task_id}' has not completed ProofEngine yet.")

        self.store.emit_event("TRUSTGATE", f"Building Harbor 0.25.x package for {task_id}...", task_id=task_id)
        pkg_dir = build_harbor_package(self.store.generated_tasks_dir, repo_rec, task)
        pkg_complete, checks, hashes = validate_package_completeness(pkg_dir, task)

        docker_ok, docker_detail, harbor_ok, harbor_ver, harbor_detail = check_docker_and_harbor()
        harbor_executed = False
        harbor_note = ""

        nop_res: Optional[ValidationPassResult] = None
        oracle_res: Optional[ValidationPassResult] = None

        if docker_ok and harbor_ok:
            self.store.emit_event("TRUSTGATE", f"Running `harbor run` NOP & ORACLE for {task_id}...", task_id=task_id)
            nop_res = _run_harbor_cli(pkg_dir, "nop", self.store.logs_dir / f"harbor_{task_id}_nop")
            oracle_res = _run_harbor_cli(pkg_dir, "oracle", self.store.logs_dir / f"harbor_{task_id}_oracle")
            if nop_res and oracle_res:
                harbor_executed = True
                harbor_note = f"Executed via {harbor_detail} + Docker."

        if not nop_res or not oracle_res:
            harbor_note = (
                f"Host check: Harbor={harbor_detail}; Docker={docker_detail}. "
                f"Executed real isolated fresh-checkout NOP & ORACLE validation via {repo_rec.test_framework}."
            )
            self.store.emit_event("TRUSTGATE", f"Running isolated NOP validation for {task_id}...", task_id=task_id)
            nop_res = _run_isolated_worktree_validation(
                Path(repo_rec.local_path),
                repo_rec.base_commit,
                pkg_dir,
                task,
                "nop",
                self.store.workspaces_dir,
                repo_rec.language,
                repo_rec.test_framework,
            )
            self.store.emit_event("TRUSTGATE", f"Running isolated ORACLE validation for {task_id}...", task_id=task_id)
            oracle_res = _run_isolated_worktree_validation(
                Path(repo_rec.local_path),
                repo_rec.base_commit,
                pkg_dir,
                task,
                "oracle",
                self.store.workspaces_dir,
                repo_rec.language,
                repo_rec.test_framework,
            )

        # Persist logs
        (self.store.logs_dir / f"trustgate_{task_id}_nop.log").write_text(nop_res.logs, encoding="utf-8")
        (self.store.logs_dir / f"trustgate_{task_id}_oracle.log").write_text(oracle_res.logs, encoding="utf-8")

        overall = pkg_complete and nop_res.reward_matched and oracle_res.reward_matched
        tg_res = TrustGateTaskResult(
            task_id=task_id,
            package_dir=str(pkg_dir),
            package_complete=pkg_complete,
            package_checks=checks,
            nop=nop_res,
            oracle=oracle_res,
            harbor_cli_executed=harbor_executed,
            harbor_note=harbor_note,
            overall_passed=overall,
            artifact_hashes=hashes,
        )
        task.trustgate = tg_res
        self.evaluate_release_gate()

        self.store.emit_event(
            "TRUSTGATE",
            f"{task_id} TrustGate {'PASSED' if overall else 'FAILED'}: "
            f"NOP reward={nop_res.actual_reward}, ORACLE reward={oracle_res.actual_reward}.",
            level="success" if overall else "error",
            task_id=task_id,
            duration_ms=(nop_res.duration_seconds + oracle_res.duration_seconds) * 1000.0,
        )
        return tg_res

    def validate_all(self) -> List[TrustGateTaskResult]:
        if len(self.store.state.tasks) != 5:
            raise RuntimeError("Exactly 5 tasks required before TrustGate validation.")
        self.store.set_stage_status("trustgate", StageStatus.RUNNING, "Packaging & validating 5 Harbor tasks")
        results: List[TrustGateTaskResult] = []
        for task in self.store.state.tasks:
            results.append(self.validate_task(task.task_id))

        rg = self.evaluate_release_gate()
        self.store.set_stage_status(
            "trustgate",
            StageStatus.PASSED if rg.ready_for_release else StageStatus.FAILED,
            "All 5 packages passed" if rg.ready_for_release else "Release gate blocked",
        )
        return results
