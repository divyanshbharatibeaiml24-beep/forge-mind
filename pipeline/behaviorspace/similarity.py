from __future__ import annotations

from typing import List, Set, Tuple

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ..models import BehavioralFingerprint, PairwiseDiversityEntry


def _jaccard(a: List[str], b: List[str]) -> float:
    sa: Set[str] = {x.lower().strip() for x in a if x.strip()}
    sb: Set[str] = {x.lower().strip() for x in b if x.strip()}
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def compute_pairwise_diversity(
    fingerprints: List[BehavioralFingerprint],
) -> Tuple[List[PairwiseDiversityEntry], List[List[float]], List[List[float]]]:
    n = len(fingerprints)
    sim_matrix: List[List[float]] = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    div_matrix: List[List[float]] = [[0.0 if i == j else 1.0 for j in range(n)] for i in range(n)]
    entries: List[PairwiseDiversityEntry] = []

    if n < 2:
        return entries, sim_matrix, div_matrix

    texts = [
        " ".join(
            [
                fp.feature_title,
                fp.primary_behavior,
                " ".join(fp.rules),
                " ".join(fp.acceptance_criteria),
            ]
        )
        for fp in fingerprints
    ]
    vectorizer = TfidfVectorizer(stop_words="english")
    tfidf = vectorizer.fit_transform(texts)
    lex_mat = cosine_similarity(tfidf)

    for i in range(n):
        for j in range(i + 1, n):
            fp_a = fingerprints[i]
            fp_b = fingerprints[j]

            cat_sim = 1.0 if fp_a.category == fp_b.category else 0.0
            io_sim = 0.5 * (_jaccard(fp_a.inputs, fp_b.inputs) + _jaccard(fp_a.outputs, fp_b.outputs))
            rules_sim = _jaccard(fp_a.rules, fp_b.rules)
            state_sim = _jaccard(fp_a.state_changes, fp_b.state_changes)
            inter_sim = _jaccard(fp_a.interactions, fp_b.interactions)

            structural_sim = round(
                0.28 * cat_sim
                + 0.22 * io_sim
                + 0.22 * rules_sim
                + 0.14 * state_sim
                + 0.14 * inter_sim,
                4,
            )
            lexical_sim = round(float(lex_mat[i, j]), 4)
            overall_sim = round(0.70 * structural_sim + 0.30 * lexical_sim, 4)
            diversity = round(max(0.0, min(1.0, 1.0 - overall_sim)), 4)

            sim_matrix[i][j] = sim_matrix[j][i] = overall_sim
            div_matrix[i][j] = div_matrix[j][i] = diversity

            shared = sorted(set(fp_a.interactions) & set(fp_b.interactions))
            distinct: List[str] = []
            if fp_a.category != fp_b.category:
                distinct.append(f"Category ({fp_a.category.value} vs {fp_b.category.value})")
            if io_sim < 0.5:
                distinct.append("Input/output contracts")
            if rules_sim < 0.5:
                distinct.append("Business rules & precedence")
            if state_sim < 0.5:
                distinct.append("State transition semantics")

            flagged = overall_sim >= 0.62 or (cat_sim == 1.0 and rules_sim >= 0.65)
            explanation = (
                f"{fp_a.task_id} ({fp_a.category.value}) vs {fp_b.task_id} ({fp_b.category.value}): "
                f"structural similarity {structural_sim:.2f}, lexical similarity {lexical_sim:.2f}. "
                + (
                    f"Differs across {', '.join(distinct)}."
                    if distinct
                    else "High structural overlap detected; review for superficial duplication."
                )
            )

            entries.append(
                PairwiseDiversityEntry(
                    task_a=fp_a.task_id,
                    task_b=fp_b.task_id,
                    overall_similarity=overall_sim,
                    diversity_score=diversity,
                    lexical_similarity=lexical_sim,
                    structural_similarity=structural_sim,
                    shared_components=shared,
                    distinct_aspects=distinct,
                    flagged_superficial=flagged,
                    explanation=explanation,
                )
            )

    return entries, sim_matrix, div_matrix
