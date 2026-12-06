from __future__ import annotations

from typing import Dict, List

from ..models import FeatureCandidate, NoveltyStatus, QualityScoreBreakdown


DEFAULT_WEIGHTS: Dict[str, float] = {
    "usefulness": 0.25,
    "novelty": 0.25,
    "feasibility": 0.20,
    "testability": 0.15,
    "regression_safety": 0.15,
}


def score_candidate(
    candidate: FeatureCandidate, weights: Dict[str, float] | None = None
) -> QualityScoreBreakdown:
    """Compute S = 0.25U + 0.25N + 0.20F + 0.15T + 0.15R normalized to [0, 1]."""
    w = weights or DEFAULT_WEIGHTS
    w_sum = sum(w.values()) or 1.0
    nw = {k: v / w_sum for k, v in w.items()}

    # Usefulness: grounded in use case richness & component coverage
    u = 0.65
    if len(candidate.use_case) > 40:
        u += 0.15
    if len(candidate.components) >= 1:
        u += 0.10
    if candidate.extension_point_id:
        u += 0.07
    u = round(min(1.0, u), 3)

    # Novelty: derived directly from NoveltyCheckResult
    if candidate.novelty_status == NoveltyStatus.DUPLICATE:
        n = 0.08
    elif candidate.novelty_status == NoveltyStatus.UNCERTAIN:
        sim = candidate.novelty_evidence.max_similarity if candidate.novelty_evidence else 0.55
        n = round(max(0.35, 1.0 - sim), 3)
    elif candidate.novelty_status == NoveltyStatus.VERIFIED:
        sim = candidate.novelty_evidence.max_similarity if candidate.novelty_evidence else 0.15
        n = round(max(0.75, min(1.0, 1.0 - sim * 0.5)), 3)
    else:
        n = 0.50

    # Feasibility: bounded complexity and clear source references
    comp_map = {"low": 0.94, "medium": 0.86, "high": 0.72}
    f = comp_map.get(candidate.complexity.lower(), 0.82)
    if candidate.source_references:
        f = min(1.0, f + 0.05)
    f = round(f, 3)

    # Testability: acceptance criteria + edge cases count
    ac_cnt = len(candidate.acceptance_criteria)
    ec_cnt = len(candidate.edge_cases)
    t = round(min(1.0, 0.50 + 0.08 * min(4, ac_cnt) + 0.06 * min(3, ec_cnt)), 3)

    # Regression safety: smaller regression surface = higher safety
    reg_cnt = len(candidate.regression_surface)
    r = round(max(0.55, 0.94 - 0.06 * max(0, reg_cnt - 1)), 3)

    composite = round(
        nw.get("usefulness", 0.25) * u
        + nw.get("novelty", 0.25) * n
        + nw.get("feasibility", 0.20) * f
        + nw.get("testability", 0.15) * t
        + nw.get("regression_safety", 0.15) * r,
        4,
    )

    return QualityScoreBreakdown(
        usefulness=u,
        novelty=n,
        feasibility=f,
        testability=t,
        regression_safety=r,
        composite_score=composite,
        weights=nw,
    )


def score_and_rank(
    candidates: List[FeatureCandidate], weights: Dict[str, float] | None = None
) -> List[FeatureCandidate]:
    for c in candidates:
        c.scores = score_candidate(c, weights)
    candidates.sort(key=lambda c: c.scores.composite_score, reverse=True)
    return candidates
