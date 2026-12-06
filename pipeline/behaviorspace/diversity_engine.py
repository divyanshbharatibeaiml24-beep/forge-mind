from __future__ import annotations

import json
import time
from typing import Dict, List

from ..models import (
    BehaviorSpaceReport,
    BehavioralDimension,
    BehavioralFingerprint,
    FeatureCandidate,
    NoveltyStatus,
    StageStatus,
    TaskSpec,
)
from ..state_store import StateStore
from .fingerprint import build_fingerprint
from .similarity import compute_pairwise_diversity


def _render_instruction_md(
    repo_name: str,
    language: str,
    test_framework: str,
    base_commit: str,
    cand: FeatureCandidate,
    fp: BehavioralFingerprint,
) -> str:
    """Render clean Harbor instruction.md without leaking patch or hidden test answers."""
    ac_lines = "\n".join(f"- [ ] {ac}" for ac in cand.acceptance_criteria)
    edge_lines = "\n".join(f"- {ec}" for ec in cand.edge_cases)
    comp_lines = "\n".join(f"- `{c}`" for c in cand.components)
    ref_lines = "\n".join(f"- `{r}`" for r in cand.source_references)
    in_lines = "\n".join(f"- `{i}`" for i in fp.inputs)
    out_lines = "\n".join(f"- `{o}`" for o in fp.outputs)
    rule_lines = "\n".join(f"- `{r}`" for r in fp.rules)
    compat_lines = "\n".join(f"- {c}" for c in fp.compatibility_requirements)

    return f"""# {fp.task_id}: {cand.name}

**Repository:** `{repo_name}` (`{language}` / `{test_framework}`)  
**Base Commit:** `{base_commit}`  
**Behavioral Dimension:** `{fp.category.value}`  

## Context & Problem Statement
{cand.problem}

**Intended Workflow:**  
{cand.use_case}

## Target Components & References
{comp_lines}

**Source References:**
{ref_lines}

## Required Observable Behavior
{cand.new_observable_behavior}

### Inputs & Outputs
**Expected Inputs:**
{in_lines}

**Expected Outputs:**
{out_lines}

### Behavioral Rules & State Semantics
{rule_lines}

### Edge Cases & Error Handling
{edge_lines}

## Backward Compatibility & Constraints
{compat_lines}
- Implement using `{language}` and the repository's native dependencies only.
- Do not introduce unrelated refactoring or break existing `{test_framework}` suites.

## Measurable Acceptance Criteria
{ac_lines}
"""


class DiversityEngine:
    """Selects exactly 5 substantively distinct tasks across behavioral dimensions."""

    def __init__(self, store: StateStore):
        self.store = store

    def select_five_tasks(self) -> BehaviorSpaceReport:
        repo_rec = self.store.state.repository
        candidates = self.store.state.candidates
        if not repo_rec:
            raise RuntimeError("No repository loaded.")
        if len(candidates) < 5:
            raise RuntimeError(f"Need at least 5 candidates to select 5 tasks, found {len(candidates)}.")

        t0 = time.perf_counter()
        self.store.set_stage_status("behaviorspace", StageStatus.RUNNING, "Evaluating behavioral fingerprints & diversity")
        self.store.emit_event("BEHAVIORSPACE", f"Analyzing diversity across {len(candidates)} feature candidates...")

        # Filter out duplicates unless fewer than 5 non-duplicates exist
        eligible = [c for c in candidates if c.novelty_status != NoveltyStatus.DUPLICATE]
        rejected: List[Dict[str, str]] = [
            {"candidate_id": c.candidate_id, "name": c.name, "reason": "Rejected by Novelty Validator (duplicate)"}
            for c in candidates
            if c.novelty_status == NoveltyStatus.DUPLICATE
        ]
        if len(eligible) < 5:
            eligible = list(candidates)

        # Pick highest-scoring candidate per distinct BehavioralDimension first
        selected: List[FeatureCandidate] = []
        used_ids = set()
        for dim in BehavioralDimension:
            dim_cands = [c for c in eligible if c.category == dim and c.candidate_id not in used_ids]
            if dim_cands:
                best = max(dim_cands, key=lambda c: c.scores.composite_score)
                selected.append(best)
                used_ids.add(best.candidate_id)

        # Fill remaining slots up to 5 with highest-scoring distinct candidates
        remaining = sorted(
            [c for c in eligible if c.candidate_id not in used_ids],
            key=lambda c: c.scores.composite_score,
            reverse=True,
        )
        for c in remaining:
            if len(selected) >= 5:
                break
            selected.append(c)
            used_ids.add(c.candidate_id)

        if len(selected) != 5:
            raise RuntimeError(f"Could not select exactly 5 tasks; got {len(selected)}.")

        for c in candidates:
            c.selected_for_task = c.candidate_id in used_ids
            if not c.selected_for_task and all(r["candidate_id"] != c.candidate_id for r in rejected):
                rejected.append(
                    {
                        "candidate_id": c.candidate_id,
                        "name": c.name,
                        "reason": "Not selected: lower composite score or redundant behavioral dimension",
                    }
                )

        fingerprints: List[BehavioralFingerprint] = []
        tasks: List[TaskSpec] = []
        for idx, cand in enumerate(selected, start=1):
            task_id = f"task_{idx:03d}"
            fp = build_fingerprint(cand, task_id)
            fingerprints.append(fp)
            inst_md = _render_instruction_md(
                repo_rec.repository_name,
                repo_rec.language,
                repo_rec.test_framework,
                repo_rec.base_commit,
                cand,
                fp,
            )
            tasks.append(
                TaskSpec(
                    task_id=task_id,
                    title=cand.name,
                    base_commit=repo_rec.base_commit,
                    fingerprint=fp,
                    instruction_md=inst_md,
                    requirements=cand.acceptance_criteria,
                    acceptance_criteria=cand.acceptance_criteria,
                )
            )

        pairwise, sim_mat, div_mat = compute_pairwise_diversity(fingerprints)
        mean_div = round(
            sum(p.diversity_score for p in pairwise) / len(pairwise), 4
        ) if pairwise else 0.0
        all_distinct = all(not p.flagged_superficial for p in pairwise)

        report = BehaviorSpaceReport(
            selected_task_ids=[t.task_id for t in tasks],
            fingerprints=fingerprints,
            pairwise_comparisons=pairwise,
            similarity_matrix=sim_mat,
            diversity_matrix=div_mat,
            rejected_candidates=rejected,
            mean_diversity=mean_div,
            all_distinct_passed=all_distinct,
        )

        self.store.state.behaviorspace = report
        self.store.state.tasks = tasks
        out_path = self.store.analysis_dir / "behaviorspace_report.json"
        out_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")

        dur = round((time.perf_counter() - t0) * 1000.0, 2)
        self.store.set_stage_status(
            "behaviorspace",
            StageStatus.PASSED if all_distinct else StageStatus.WARNING,
            f"5 tasks selected (mean diversity {mean_div:.2f})",
        )
        self.store.emit_event(
            "BEHAVIORSPACE",
            f"Selected 5 tasks ({', '.join(report.selected_task_ids)}) with mean diversity {mean_div:.2f}.",
            level="success" if all_distinct else "warning",
            duration_ms=dur,
        )
        return report
