from __future__ import annotations

from typing import Any, Dict

from ..models import PipelineState, StageStatus


STAGE_ORDER = [
    "repository",
    "baseline",
    "repodna",
    "needfinder",
    "novelty",
    "behaviorspace",
    "proofengine",
    "trustgate",
]


def compute_kpis(state: PipelineState) -> Dict[str, Any]:
    completed_stages = sum(
        1 for s in STAGE_ORDER if state.stage_statuses.get(s) in (StageStatus.PASSED, StageStatus.WARNING)
    )
    progress_pct = round((completed_stages / len(STAGE_ORDER)) * 100)

    repo = state.repository
    repo_status = "NOT LOADED"
    if repo:
        if repo.baseline.status == StageStatus.PASSED:
            repo_status = "BASELINE PASSED"
        elif repo.baseline.status == StageStatus.FAILED:
            repo_status = "BASELINE FAILED"
        elif repo.commit_provenance_verified:
            repo_status = "VERIFIED CHECKOUT"
        else:
            repo_status = "ZIP UNVERIFIED"

    nop_passed = sum(
        1 for t in state.tasks if t.trustgate and t.trustgate.nop.reward_matched
    )
    oracle_passed = sum(
        1 for t in state.tasks if t.trustgate and t.trustgate.oracle.reward_matched
    )
    proof_passed = sum(
        1 for t in state.tasks if t.proof and t.proof.status == StageStatus.PASSED
    )

    mut_scores = [
        t.proof.mutation_score
        for t in state.tasks
        if t.proof and t.proof.mutation_score is not None
    ]
    avg_mutation = round(sum(mut_scores) / len(mut_scores), 1) if mut_scores else None

    return {
        "repository_status": repo_status,
        "repository_name": repo.repository_name if repo else None,
        "base_commit": repo.base_commit if repo else None,
        "analysis_progress_pct": progress_pct,
        "completed_stages": completed_stages,
        "total_stages": len(STAGE_ORDER),
        "discovered_candidates": len(state.candidates),
        "generated_tasks": len(state.tasks),
        "target_tasks": 5,
        "proof_passed": proof_passed,
        "nop_passed": nop_passed,
        "oracle_passed": oracle_passed,
        "avg_mutation_score": avg_mutation,
        "release_ready": state.release_gate.ready_for_release,
    }
