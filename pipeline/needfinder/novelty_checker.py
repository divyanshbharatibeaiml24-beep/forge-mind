from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Set

from git import Repo

from ..models import (
    FeatureCandidate,
    NoveltyCheckResult,
    NoveltyMatch,
    NoveltyStatus,
    RepoDNAReport,
    StageStatus,
)
from ..state_store import StateStore


STOPWORDS = {
    "the", "and", "for", "with", "from", "into", "that", "this", "when", "where",
    "new", "add", "support", "feature", "method", "class", "function", "command",
    "based", "using", "allow", "should", "must", "existing", "behavior", "system",
    "option", "value", "values", "data", "file", "files", "user", "users",
}


def _extract_keywords(candidate: FeatureCandidate) -> Set[str]:
    text = " ".join(
        [
            candidate.name,
            candidate.new_observable_behavior,
            " ".join(candidate.acceptance_criteria[:3]),
        ]
    ).lower()
    tokens = set(re.findall(r"[a-z_][a-z0-9_]{2,}", text))
    # Split snake_case tokens too
    expanded: Set[str] = set()
    for tok in tokens:
        expanded.add(tok)
        for part in tok.split("_"):
            if len(part) >= 3:
                expanded.add(part)
    return {t for t in expanded if t not in STOPWORDS}


def _token_overlap(kw: Set[str], text: str) -> float:
    if not kw or not text:
        return 0.0
    words = set(re.findall(r"[a-z_][a-z0-9_]{2,}", text.lower()))
    if not words:
        return 0.0
    inter = kw & words
    # Focus on how much of the candidate's distinctive concepts appear in target text
    return round(min(1.0, len(inter) / max(3, len(kw) * 0.65)), 3)


class NoveltyChecker:
    """Deterministic repository-relative novelty validator across source, APIs, docs, tests, and Git history."""

    def __init__(self, store: StateStore):
        self.store = store

    def check_candidate(
        self,
        candidate: FeatureCandidate,
        repo_path: Path,
        repodna: RepoDNAReport,
    ) -> NoveltyCheckResult:
        kw = _extract_keywords(candidate)
        # Exclude names of existing components being extended from duplicate signal
        component_tokens = set()
        for comp in candidate.components:
            for part in re.findall(r"[a-z_][a-z0-9_]{2,}", comp.lower()):
                component_tokens.add(part)
        novel_kw = kw - component_tokens or kw

        source_matches: List[NoveltyMatch] = []
        api_matches: List[NoveltyMatch] = []
        doc_matches: List[NoveltyMatch] = []
        test_matches: List[NoveltyMatch] = []
        git_matches: List[NoveltyMatch] = []

        # 1. Source-code inspection
        for rel in repodna.source_files[:80]:
            fpath = repo_path / rel
            if not fpath.exists():
                continue
            lines = fpath.read_text(encoding="utf-8", errors="ignore").splitlines()
            for idx, line in enumerate(lines, start=1):
                sim = _token_overlap(novel_kw, line)
                if sim >= 0.45:
                    source_matches.append(
                        NoveltyMatch(
                            source="source_code",
                            file_or_commit=rel,
                            line_or_ref=f"L{idx}",
                            snippet=line.strip()[:180],
                            similarity=sim,
                        )
                    )
                    if len(source_matches) >= 8:
                        break
            if len(source_matches) >= 8:
                break

        # 2. Public API comparison
        for sym in repodna.public_apis:
            blob = f"{sym.name} {sym.signature} {sym.docstring}"
            sim = _token_overlap(novel_kw, blob)
            if sim >= 0.40:
                api_matches.append(
                    NoveltyMatch(
                        source="public_api",
                        file_or_commit=sym.file_path,
                        line_or_ref=f"L{sym.line_start} ({sym.name})",
                        snippet=(sym.signature + " " + sym.docstring)[:180].strip(),
                        similarity=sim,
                    )
                )

        # 3. Documentation inspection
        for rel in repodna.doc_files[:30]:
            fpath = repo_path / rel
            if not fpath.exists():
                continue
            for idx, line in enumerate(
                fpath.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1
            ):
                sim = _token_overlap(novel_kw, line)
                if sim >= 0.45:
                    doc_matches.append(
                        NoveltyMatch(
                            source="documentation",
                            file_or_commit=rel,
                            line_or_ref=f"L{idx}",
                            snippet=line.strip()[:180],
                            similarity=sim,
                        )
                    )
                    if len(doc_matches) >= 6:
                        break

        # 4. Test-suite inspection
        for rel in repodna.test_files[:60]:
            fpath = repo_path / rel
            if not fpath.exists():
                continue
            for idx, line in enumerate(
                fpath.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1
            ):
                sim = _token_overlap(novel_kw, line)
                if sim >= 0.45:
                    test_matches.append(
                        NoveltyMatch(
                            source="test_suite",
                            file_or_commit=rel,
                            line_or_ref=f"L{idx}",
                            snippet=line.strip()[:180],
                            similarity=sim,
                        )
                    )
                    if len(test_matches) >= 6:
                        break

        # 5. Git commit history inspection
        try:
            git_repo = Repo(repo_path)
            for commit in git_repo.iter_commits(max_count=60):
                msg = (commit.message or "").strip()
                sim = _token_overlap(novel_kw, msg)
                if sim >= 0.40:
                    git_matches.append(
                        NoveltyMatch(
                            source="git_history",
                            file_or_commit=commit.hexsha[:10],
                            line_or_ref=commit.committed_datetime.strftime("%Y-%m-%d"),
                            snippet=msg.splitlines()[0][:180],
                            similarity=sim,
                        )
                    )
                    if len(git_matches) >= 5:
                        break
        except Exception:
            pass

        api_matches.sort(key=lambda m: m.similarity, reverse=True)
        api_matches = api_matches[:6]

        all_sims = [
            m.similarity
            for m in (source_matches + api_matches + doc_matches + test_matches + git_matches)
        ]
        max_sim = max(all_sims) if all_sims else 0.0

        warnings: List[str] = []
        if max_sim >= 0.78 or len(api_matches) >= 3 and max_sim >= 0.68:
            status = NoveltyStatus.DUPLICATE
            warnings.append(
                f"High similarity ({max_sim:.2f}) found against existing APIs/source/tests; candidate likely duplicates existing behavior."
            )
            rationale = "Rejected as duplicate: core feature concepts closely match existing codebase artifacts."
        elif max_sim >= 0.52 or (len(api_matches) >= 1 and len(test_matches) >= 1):
            status = NoveltyStatus.UNCERTAIN
            warnings.append(
                f"Moderate overlap ({max_sim:.2f}) detected with existing code or tests. Manual inspection recommended."
            )
            rationale = "Partial keyword/API overlap detected; requires verification that proposed behavior extends rather than duplicates."
        else:
            status = NoveltyStatus.VERIFIED
            rationale = (
                f"Verified novel relative to base commit {repodna.base_commit[:10]}: "
                f"max overlap {max_sim:.2f} across source, public APIs, docs, tests, and git history."
            )

        return NoveltyCheckResult(
            candidate_id=candidate.candidate_id,
            status=status,
            max_similarity=max_sim,
            source_code_matches=source_matches,
            api_matches=api_matches,
            doc_matches=doc_matches,
            test_matches=test_matches,
            git_history_matches=git_matches,
            warnings=warnings,
            rationale=rationale,
        )

    def validate_all(self) -> List[FeatureCandidate]:
        repo_rec = self.store.state.repository
        repodna = self.store.state.repodna
        candidates = self.store.state.candidates
        if not repo_rec or not repodna:
            raise RuntimeError("Repository and RepoDNA analysis are required before Novelty Validation.")

        self.store.set_stage_status("novelty", StageStatus.RUNNING, "Checking novelty across 5 evidence sources")
        self.store.emit_event("NOVELTY_VALIDATOR", f"Validating novelty for {len(candidates)} candidates...")

        repo_path = Path(repo_rec.local_path)
        for cand in candidates:
            res = self.check_candidate(cand, repo_path, repodna)
            cand.novelty_evidence = res
            if res.manual_override:
                cand.novelty_status = res.manual_override
            else:
                cand.novelty_status = res.status

        verified_cnt = sum(1 for c in candidates if c.novelty_status == NoveltyStatus.VERIFIED)
        uncertain_cnt = sum(1 for c in candidates if c.novelty_status == NoveltyStatus.UNCERTAIN)
        dup_cnt = sum(1 for c in candidates if c.novelty_status == NoveltyStatus.DUPLICATE)

        self.store.set_stage_status(
            "novelty",
            StageStatus.PASSED if verified_cnt >= 5 else StageStatus.WARNING,
            f"{verified_cnt} verified, {uncertain_cnt} uncertain, {dup_cnt} duplicate",
        )
        self.store.emit_event(
            "NOVELTY_VALIDATOR",
            f"Novelty audit complete: {verified_cnt} verified, {uncertain_cnt} uncertain, {dup_cnt} duplicates.",
            level="success" if verified_cnt >= 5 else "warning",
        )
        return candidates
