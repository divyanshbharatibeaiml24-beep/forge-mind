from __future__ import annotations

from pathlib import Path
from pipeline.behaviorspace.diversity_engine import DiversityEngine
from pipeline.llm_client import NvidiaClient
from pipeline.models import StageStatus
from pipeline.needfinder.feature_discovery import FeatureDiscoveryEngine
from pipeline.proofengine.reference_builder import ProofEngineBuilder
from pipeline.repodna.analyzer import RepoDNAAnalyzer
from pipeline.reporting.report_generator import build_evidence_bundle, generate_pdf_report
from pipeline.repository_manager import RepositoryManager
from pipeline.sample_repo import create_sample_python_cli_repo
from pipeline.state_store import StateStore
from pipeline.trustgate.execution_validator import TrustGateValidator


def test_full_end_to_end_pipeline(tmp_path: Path):
    # Create isolated sample repo & pipeline workspace
    seed_repo = tmp_path / "seed_taskkit"
    create_sample_python_cli_repo(seed_repo)

    store = StateStore(tmp_path / "forge_work")
    llm = NvidiaClient()
    llm.update_config(api_key="")  # deterministic mode

    repo_mgr = RepositoryManager(store)
    rec = repo_mgr.load_from_github_or_path(str(seed_repo))
    assert len(rec.base_commit) == 40
    assert rec.working_tree_clean is True
    assert rec.language == "python"
    assert rec.test_framework == "pytest"

    baseline = repo_mgr.run_baseline()
    assert baseline.status == StageStatus.PASSED
    assert baseline.passed_count >= 4

    repodna = RepoDNAAnalyzer(store).analyze()
    assert len(repodna.source_files) >= 4
    assert len(repodna.extension_points) >= 4
    assert len(repodna.dependencies) >= 1

    cands = FeatureDiscoveryEngine(store, llm).discover(use_llm=False)
    assert len(cands) >= 5

    bspace = DiversityEngine(store).select_five_tasks()
    assert len(bspace.selected_task_ids) == 5
    assert len(store.state.tasks) == 5
    assert bspace.all_distinct_passed is True

    proofs = ProofEngineBuilder(store, llm).build_all(use_llm=False, run_mutations=True)
    assert len(proofs) == 5
    for p in proofs:
        assert p.patch_applies_cleanly is True
        assert p.feature_test_run.exit_code == 0
        assert p.regression_test_run.exit_code == 0
        assert p.non_equivalent_mutants > 0
        assert p.mutation_score is not None and p.mutation_score > 0

    tg_results = TrustGateValidator(store).validate_all()
    assert len(tg_results) == 5
    for tg in tg_results:
        assert tg.package_complete is True
        assert tg.nop.actual_reward == 0.0
        assert tg.nop.reward_matched is True
        assert tg.oracle.actual_reward == 1.0
        assert tg.oracle.reward_matched is True
        assert tg.overall_passed is True

    assert store.state.release_gate.ready_for_release is True

    bundle = build_evidence_bundle(store)
    assert bundle["kpis"]["nop_passed"] == 5
    assert bundle["kpis"]["oracle_passed"] == 5
    pdf = generate_pdf_report(store)
    assert pdf.is_file() and pdf.stat().st_size > 1000
