from __future__ import annotations

import argparse
from pathlib import Path

from .behaviorspace.diversity_engine import DiversityEngine
from .llm_client import NvidiaClient
from .models import StageStatus
from .needfinder.feature_discovery import FeatureDiscoveryEngine
from .proofengine.reference_builder import ProofEngineBuilder
from .repodna.analyzer import RepoDNAAnalyzer
from .reporting.report_generator import build_evidence_bundle, generate_pdf_report
from .repository_manager import RepositoryManager
from .state_store import StateStore
from .trustgate.execution_validator import TrustGateValidator


def run_factory(
    repository: str,
    commit: str | None = None,
    task_count: int = 5,
    output_dir: str = "generated_tasks",
    use_llm: bool = True,
) -> dict:
    root = Path.cwd()
    store = StateStore(root)
    store.generated_tasks_dir = root / output_dir
    store.generated_tasks_dir.mkdir(parents=True, exist_ok=True)

    llm = NvidiaClient()
    repo_mgr = RepositoryManager(store)
    repo_rec = repo_mgr.load_from_github_or_path(repository, ref=commit)
    baseline = repo_mgr.run_baseline()
    if baseline.status != StageStatus.PASSED:
        raise RuntimeError(f"Baseline suite failed on {repo_rec.base_commit}: {baseline.error_message}")

    RepoDNAAnalyzer(store).analyze()
    FeatureDiscoveryEngine(store, llm).discover(use_llm=use_llm)
    DiversityEngine(store).select_five_tasks()
    ProofEngineBuilder(store, llm).build_all(use_llm=use_llm)
    TrustGateValidator(store).validate_all()

    bundle = build_evidence_bundle(store, model_name=llm.config.model if llm.config.is_configured else "deterministic")
    generate_pdf_report(store, model_name=llm.config.model if llm.config.is_configured else "deterministic")
    return bundle


def main() -> None:
    parser = argparse.ArgumentParser(description="FORGE-MIND Autonomous Coding Task Factory")
    parser.add_argument("--repository", required=True, help="GitHub URL, owner/repo, or local git path")
    parser.add_argument("--commit", default=None, help="Branch, tag, or commit SHA")
    parser.add_argument("--tasks", type=int, default=5, help="Number of tasks (Track 1 requires 5)")
    parser.add_argument("--output", default="generated_tasks", help="Output directory for Harbor packages")
    parser.add_argument("--no-llm", action="store_true", help="Disable NVIDIA LLM calls and use deterministic synthesis")
    args = parser.parse_args()

    bundle = run_factory(
        repository=args.repository,
        commit=args.commit,
        task_count=args.tasks,
        output_dir=args.output,
        use_llm=not args.no_llm,
    )
    print(f"FORGE-MIND completed. Release Ready = {bundle['release_gate']['ready_for_release']}")


if __name__ == "__main__":
    main()
