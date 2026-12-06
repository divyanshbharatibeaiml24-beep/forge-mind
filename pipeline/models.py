from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class StageStatus(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    WARNING = "warning"
    UNAVAILABLE = "unavailable"


class NoveltyStatus(str, Enum):
    PENDING = "pending"
    VERIFIED = "verified"
    UNCERTAIN = "uncertain"
    DUPLICATE = "duplicate"


class BehavioralDimension(str, Enum):
    CONFIGURATION = "configuration"
    STATE_LIFECYCLE = "state_lifecycle"
    COMPOSITION_INTERACTION = "composition_interaction"
    DATA_TRANSFORMATION = "data_transformation"
    POLICY_CONTROL = "policy_control"


class LiveEvent(BaseModel):
    id: str
    timestamp: str = Field(default_factory=utc_now_iso)
    stage: str
    task_id: Optional[str] = None
    level: str = "info"  # info, success, warning, error
    message: str
    duration_ms: Optional[float] = None


class StageTiming(BaseModel):
    stage: str
    started_at: str
    finished_at: Optional[str] = None
    duration_ms: float = 0.0
    status: StageStatus = StageStatus.RUNNING
    detail: str = ""


class BaselineTestResult(BaseModel):
    status: StageStatus = StageStatus.IDLE
    command: str = ""
    exit_code: Optional[int] = None
    passed_count: int = 0
    failed_count: int = 0
    skipped_count: int = 0
    total_count: int = 0
    duration_seconds: float = 0.0
    stdout: str = ""
    stderr: str = ""
    executed_at: Optional[str] = None
    error_message: Optional[str] = None


class DependencyItem(BaseModel):
    name: str
    spec: str = ""
    source_file: str = ""
    kind: str = "runtime"


class RepositoryRecord(BaseModel):
    repo_id: str
    repository_name: str
    repository_url: Optional[str] = None
    source_type: str = "github"  # github | zip | local
    local_path: str
    language: str = "unknown"
    detected_languages: List[str] = Field(default_factory=list)
    test_framework: str = "unknown"
    frameworks: List[str] = Field(default_factory=list)
    branch: Optional[str] = None
    available_branches: List[str] = Field(default_factory=list)
    available_commits: List[Dict[str, str]] = Field(default_factory=list)
    base_commit: str = ""
    commit_provenance_verified: bool = False
    provenance_warning: Optional[str] = None
    working_tree_clean: bool = False
    dependencies: List[DependencyItem] = Field(default_factory=list)
    file_count: int = 0
    baseline: BaselineTestResult = Field(default_factory=BaselineTestResult)
    created_at: str = Field(default_factory=utc_now_iso)


# ---------------- RepoDNA Models ----------------

class CodeSymbol(BaseModel):
    name: str
    kind: str  # function | class | method | interface | struct
    module: str
    file_path: str
    line_start: int
    line_end: int
    signature: str = ""
    decorators: List[str] = Field(default_factory=list)
    docstring: str = ""
    is_public: bool = True


class DependencyEdge(BaseModel):
    source: str
    target: str
    relation: str = "imports"
    evidence_file: str
    evidence_line: Optional[int] = None
    confidence: float = 1.0
    inferred: bool = False


class ExtensionPoint(BaseModel):
    id: str
    name: str
    file_path: str
    line_start: int
    symbol: str
    kind: str  # hook | registry | decorator | base_class | config | formatter | validator
    rationale: str
    related_tests: List[str] = Field(default_factory=list)
    confidence: float = 0.85


class ExistingBehavior(BaseModel):
    id: str
    title: str
    summary: str
    module: str
    evidence_files: List[str] = Field(default_factory=list)
    related_tests: List[str] = Field(default_factory=list)


class TestMapping(BaseModel):
    test_file: str
    test_names: List[str] = Field(default_factory=list)
    covered_modules: List[str] = Field(default_factory=list)


class RepoDNAReport(BaseModel):
    repository: str
    language: str
    test_framework: str
    base_commit: str
    generated_at: str = Field(default_factory=utc_now_iso)
    directory_tree: Dict[str, Any] = Field(default_factory=dict)
    source_files: List[str] = Field(default_factory=list)
    test_files: List[str] = Field(default_factory=list)
    doc_files: List[str] = Field(default_factory=list)
    config_files: List[str] = Field(default_factory=list)
    modules: List[Dict[str, Any]] = Field(default_factory=list)
    classes: List[CodeSymbol] = Field(default_factory=list)
    functions: List[CodeSymbol] = Field(default_factory=list)
    public_apis: List[CodeSymbol] = Field(default_factory=list)
    dependencies: List[DependencyEdge] = Field(default_factory=list)
    existing_features: List[ExistingBehavior] = Field(default_factory=list)
    existing_tests: List[TestMapping] = Field(default_factory=list)
    extension_points: List[ExtensionPoint] = Field(default_factory=list)
    architecture_summary: str = ""
    analysis_notes: List[str] = Field(default_factory=list)


# ---------------- NeedFinder & Novelty Models ----------------

class NoveltyMatch(BaseModel):
    source: str  # source_code | public_api | documentation | test_suite | git_history
    file_or_commit: str
    line_or_ref: str = ""
    snippet: str
    similarity: float = 0.0


class NoveltyCheckResult(BaseModel):
    candidate_id: str
    status: NoveltyStatus = NoveltyStatus.PENDING
    max_similarity: float = 0.0
    source_code_matches: List[NoveltyMatch] = Field(default_factory=list)
    api_matches: List[NoveltyMatch] = Field(default_factory=list)
    doc_matches: List[NoveltyMatch] = Field(default_factory=list)
    test_matches: List[NoveltyMatch] = Field(default_factory=list)
    git_history_matches: List[NoveltyMatch] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    rationale: str = ""
    manual_override: Optional[NoveltyStatus] = None
    override_reason: Optional[str] = None
    checked_at: str = Field(default_factory=utc_now_iso)


class QualityScoreBreakdown(BaseModel):
    usefulness: float = 0.0
    novelty: float = 0.0
    feasibility: float = 0.0
    testability: float = 0.0
    regression_safety: float = 0.0
    composite_score: float = 0.0
    weights: Dict[str, float] = Field(
        default_factory=lambda: {
            "usefulness": 0.25,
            "novelty": 0.25,
            "feasibility": 0.20,
            "testability": 0.15,
            "regression_safety": 0.15,
        }
    )


class FeatureCandidate(BaseModel):
    candidate_id: str
    name: str
    category: BehavioralDimension
    problem: str
    use_case: str
    new_observable_behavior: str
    components: List[str] = Field(default_factory=list)
    source_references: List[str] = Field(default_factory=list)
    extension_point_id: Optional[str] = None
    acceptance_criteria: List[str] = Field(default_factory=list)
    edge_cases: List[str] = Field(default_factory=list)
    regression_surface: List[str] = Field(default_factory=list)
    complexity: str = "medium"
    novelty_status: NoveltyStatus = NoveltyStatus.PENDING
    novelty_evidence: Optional[NoveltyCheckResult] = None
    scores: QualityScoreBreakdown = Field(default_factory=QualityScoreBreakdown)
    generation_source: str = "deterministic"  # nvidia_llm | deterministic
    selected_for_task: bool = False


# ---------------- BehaviorSpace Models ----------------

class BehavioralFingerprint(BaseModel):
    task_id: str
    candidate_id: str
    feature_title: str
    category: BehavioralDimension
    primary_behavior: str
    inputs: List[str] = Field(default_factory=list)
    outputs: List[str] = Field(default_factory=list)
    rules: List[str] = Field(default_factory=list)
    state_changes: List[str] = Field(default_factory=list)
    interactions: List[str] = Field(default_factory=list)
    error_handling: List[str] = Field(default_factory=list)
    compatibility_requirements: List[str] = Field(default_factory=list)
    acceptance_criteria: List[str] = Field(default_factory=list)
    novelty_status: NoveltyStatus = NoveltyStatus.PENDING


class PairwiseDiversityEntry(BaseModel):
    task_a: str
    task_b: str
    overall_similarity: float
    diversity_score: float
    lexical_similarity: float
    structural_similarity: float
    shared_components: List[str] = Field(default_factory=list)
    distinct_aspects: List[str] = Field(default_factory=list)
    flagged_superficial: bool = False
    explanation: str = ""


class BehaviorSpaceReport(BaseModel):
    selected_task_ids: List[str] = Field(default_factory=list)
    fingerprints: List[BehavioralFingerprint] = Field(default_factory=list)
    pairwise_comparisons: List[PairwiseDiversityEntry] = Field(default_factory=list)
    similarity_matrix: List[List[float]] = Field(default_factory=list)
    diversity_matrix: List[List[float]] = Field(default_factory=list)
    rejected_candidates: List[Dict[str, str]] = Field(default_factory=list)
    mean_diversity: float = 0.0
    all_distinct_passed: bool = False
    generated_at: str = Field(default_factory=utc_now_iso)


# ---------------- ProofEngine Models ----------------

class TraceabilityLink(BaseModel):
    requirement_id: str
    requirement_text: str
    test_ids: List[str] = Field(default_factory=list)
    status: str = "unverified"  # passed | failed | unverified


class MutantResult(BaseModel):
    mutant_id: str
    file_path: str
    line_number: int
    mutation_type: str
    original_code: str
    mutated_code: str
    status: str  # killed | survived | equivalent | error
    detecting_tests: List[str] = Field(default_factory=list)
    duration_ms: float = 0.0


class TestRunSummary(BaseModel):
    command: str = ""
    exit_code: Optional[int] = None
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    total: int = 0
    failed_test_names: List[str] = Field(default_factory=list)
    passed_test_names: List[str] = Field(default_factory=list)
    duration_seconds: float = 0.0
    stdout: str = ""
    stderr: str = ""


class ProofEngineTaskResult(BaseModel):
    task_id: str
    worktree_path: str = ""
    base_commit: str = ""
    patch_path: str = ""
    reference_patch: str = ""
    patch_applies_cleanly: bool = False
    patch_apply_log: str = ""
    changed_files: List[str] = Field(default_factory=list)
    feature_test_file: str = ""
    feature_test_code: str = ""
    feature_test_names: List[str] = Field(default_factory=list)
    regression_test_files: List[str] = Field(default_factory=list)
    regression_test_names: List[str] = Field(default_factory=list)
    feature_test_run: TestRunSummary = Field(default_factory=TestRunSummary)
    regression_test_run: TestRunSummary = Field(default_factory=TestRunSummary)
    traceability: List[TraceabilityLink] = Field(default_factory=list)
    mutants: List[MutantResult] = Field(default_factory=list)
    mutation_score: Optional[float] = None
    killed_mutants: int = 0
    non_equivalent_mutants: int = 0
    generation_source: str = "deterministic"
    status: StageStatus = StageStatus.IDLE
    duration_seconds: float = 0.0
    error_message: Optional[str] = None


# ---------------- TrustGate Models ----------------

class ValidationPassResult(BaseModel):
    mode: str  # nop | oracle
    execution_backend: str = "isolated_worktree"  # harbor_docker | isolated_worktree
    expected_reward: float
    actual_reward: Optional[float] = None
    reward_matched: bool = False
    feature_tests_passed: int = 0
    feature_tests_failed: int = 0
    feature_failure_reason_verified: bool = False
    regression_tests_passed: int = 0
    regression_tests_failed: int = 0
    environment_status: str = "not_run"
    exit_code: Optional[int] = None
    duration_seconds: float = 0.0
    logs: str = ""
    executed_at: Optional[str] = None


class PackageCheckItem(BaseModel):
    name: str
    passed: bool
    detail: str


class TrustGateTaskResult(BaseModel):
    task_id: str
    package_dir: str = ""
    package_complete: bool = False
    package_checks: List[PackageCheckItem] = Field(default_factory=list)
    nop: ValidationPassResult = Field(
        default_factory=lambda: ValidationPassResult(mode="nop", expected_reward=0.0)
    )
    oracle: ValidationPassResult = Field(
        default_factory=lambda: ValidationPassResult(mode="oracle", expected_reward=1.0)
    )
    harbor_cli_executed: bool = False
    harbor_note: str = ""
    overall_passed: bool = False
    artifact_hashes: Dict[str, str] = Field(default_factory=dict)


class ReleaseGateStatus(BaseModel):
    ready_for_release: bool = False
    gates: List[PackageCheckItem] = Field(default_factory=list)
    evaluated_at: str = Field(default_factory=utc_now_iso)


# ---------------- Settings & System Health ----------------

class SystemHealth(BaseModel):
    repository_connected: bool = False
    repository_label: str = "No repository loaded"
    nvidia_api_configured: bool = False
    nvidia_api_verified: bool = False
    nvidia_model: str = "meta/llama-3.3-70b-instruct"
    nvidia_latency_ms: Optional[float] = None
    nvidia_last_tokens: Optional[Dict[str, int]] = None
    nvidia_status_detail: str = "Not configured"
    docker_available: bool = False
    docker_detail: str = "Checking..."
    harbor_available: bool = False
    harbor_version: Optional[str] = None
    harbor_detail: str = "Not installed"


class TaskSpec(BaseModel):
    task_id: str
    title: str
    base_commit: str
    fingerprint: BehavioralFingerprint
    instruction_md: str
    requirements: List[str] = Field(default_factory=list)
    acceptance_criteria: List[str] = Field(default_factory=list)
    proof: Optional[ProofEngineTaskResult] = None
    trustgate: Optional[TrustGateTaskResult] = None


class PipelineState(BaseModel):
    run_id: str = "default"
    repository: Optional[RepositoryRecord] = None
    repodna: Optional[RepoDNAReport] = None
    candidates: List[FeatureCandidate] = Field(default_factory=list)
    behaviorspace: Optional[BehaviorSpaceReport] = None
    tasks: List[TaskSpec] = Field(default_factory=list)
    release_gate: ReleaseGateStatus = Field(default_factory=ReleaseGateStatus)
    stage_statuses: Dict[str, StageStatus] = Field(
        default_factory=lambda: {
            "repository": StageStatus.IDLE,
            "baseline": StageStatus.IDLE,
            "repodna": StageStatus.IDLE,
            "needfinder": StageStatus.IDLE,
            "novelty": StageStatus.IDLE,
            "behaviorspace": StageStatus.IDLE,
            "proofengine": StageStatus.IDLE,
            "trustgate": StageStatus.IDLE,
        }
    )
    stage_timings: List[StageTiming] = Field(default_factory=list)
    events: List[LiveEvent] = Field(default_factory=list)
    manual_corrections: List[Dict[str, str]] = Field(default_factory=list)
    scoring_weights: Dict[str, float] = Field(
        default_factory=lambda: {
            "usefulness": 0.25,
            "novelty": 0.25,
            "feasibility": 0.20,
            "testability": 0.15,
            "regression_safety": 0.15,
        }
    )
    updated_at: str = Field(default_factory=utc_now_iso)
