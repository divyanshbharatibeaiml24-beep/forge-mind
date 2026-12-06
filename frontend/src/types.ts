export type StageStatus = 'idle' | 'running' | 'passed' | 'failed' | 'warning' | 'unavailable';
export type NoveltyStatus = 'pending' | 'verified' | 'uncertain' | 'duplicate';
export type NavKey =
  | 'overview'
  | 'repo'
  | 'repodna'
  | 'needfinder'
  | 'novelty'
  | 'behaviorspace'
  | 'proofengine'
  | 'trustgate'
  | 'packages'
  | 'evidence'
  | 'settings';

export interface LiveEvent {
  id: string;
  timestamp: string;
  stage: string;
  task_id?: string | null;
  level: 'info' | 'success' | 'warning' | 'error';
  message: string;
  duration_ms?: number | null;
}

export interface StageTiming {
  stage: string;
  started_at: string;
  finished_at?: string | null;
  duration_ms: number;
  status: StageStatus;
  detail: string;
}

export interface BaselineTestResult {
  status: StageStatus;
  command: string;
  exit_code?: number | null;
  passed_count: number;
  failed_count: number;
  skipped_count: number;
  total_count: number;
  duration_seconds: number;
  stdout: string;
  stderr: string;
  executed_at?: string | null;
  error_message?: string | null;
}

export interface DependencyItem {
  name: string;
  spec: string;
  source_file: string;
  kind: string;
}

export interface RepositoryRecord {
  repo_id: string;
  repository_name: string;
  repository_url?: string | null;
  source_type: string;
  local_path: string;
  language: string;
  detected_languages: string[];
  test_framework: string;
  frameworks: string[];
  branch?: string | null;
  available_branches: string[];
  available_commits: Array<{ sha: string; short_sha: string; message: string; author: string; date: string }>;
  base_commit: string;
  commit_provenance_verified: boolean;
  provenance_warning?: string | null;
  working_tree_clean: boolean;
  dependencies: DependencyItem[];
  file_count: number;
  baseline: BaselineTestResult;
  created_at: string;
}

export interface CodeSymbol {
  name: string;
  kind: string;
  module: string;
  file_path: string;
  line_start: number;
  line_end: number;
  signature: string;
  decorators: string[];
  docstring: string;
  is_public: boolean;
}

export interface DependencyEdge {
  source: string;
  target: string;
  relation: string;
  evidence_file: string;
  evidence_line?: number | null;
  confidence: number;
  inferred: boolean;
}

export interface ExtensionPoint {
  id: string;
  name: string;
  file_path: string;
  line_start: number;
  symbol: string;
  kind: string;
  rationale: string;
  related_tests: string[];
  confidence: number;
}

export interface RepoDNAReport {
  repository: string;
  language: string;
  test_framework: string;
  base_commit: string;
  generated_at: string;
  directory_tree: any;
  source_files: string[];
  test_files: string[];
  doc_files: string[];
  config_files: string[];
  modules: Array<{ module: string; file_path: string; classes: number; functions: number; loc: number; in_degree: number; out_degree: number }>;
  classes: CodeSymbol[];
  functions: CodeSymbol[];
  public_apis: CodeSymbol[];
  dependencies: DependencyEdge[];
  existing_features: Array<{ id: string; title: string; summary: string; module: string; evidence_files: string[]; related_tests: string[] }>;
  existing_tests: Array<{ test_file: string; test_names: string[]; covered_modules: string[] }>;
  extension_points: ExtensionPoint[];
  architecture_summary: string;
  analysis_notes: string[];
}

export interface NoveltyMatch {
  source: string;
  file_or_commit: string;
  line_or_ref: string;
  snippet: string;
  similarity: number;
}

export interface NoveltyCheckResult {
  candidate_id: string;
  status: NoveltyStatus;
  max_similarity: number;
  source_code_matches: NoveltyMatch[];
  api_matches: NoveltyMatch[];
  doc_matches: NoveltyMatch[];
  test_matches: NoveltyMatch[];
  git_history_matches: NoveltyMatch[];
  warnings: string[];
  rationale: string;
  manual_override?: NoveltyStatus | null;
  override_reason?: string | null;
  checked_at: string;
}

export interface FeatureCandidate {
  candidate_id: string;
  name: string;
  category: string;
  problem: string;
  use_case: string;
  new_observable_behavior: string;
  components: string[];
  source_references: string[];
  extension_point_id?: string | null;
  acceptance_criteria: string[];
  edge_cases: string[];
  regression_surface: string[];
  complexity: string;
  novelty_status: NoveltyStatus;
  novelty_evidence?: NoveltyCheckResult | null;
  scores: {
    usefulness: number;
    novelty: number;
    feasibility: number;
    testability: number;
    regression_safety: number;
    composite_score: number;
    weights: Record<string, number>;
  };
  generation_source: string;
  selected_for_task: boolean;
}

export interface BehavioralFingerprint {
  task_id: string;
  candidate_id: string;
  feature_title: string;
  category: string;
  primary_behavior: string;
  inputs: string[];
  outputs: string[];
  rules: string[];
  state_changes: string[];
  interactions: string[];
  error_handling: string[];
  compatibility_requirements: string[];
  acceptance_criteria: string[];
  novelty_status: NoveltyStatus;
}

export interface PairwiseDiversityEntry {
  task_a: string;
  task_b: string;
  overall_similarity: number;
  diversity_score: number;
  lexical_similarity: number;
  structural_similarity: number;
  shared_components: string[];
  distinct_aspects: string[];
  flagged_superficial: boolean;
  explanation: string;
}

export interface BehaviorSpaceReport {
  selected_task_ids: string[];
  fingerprints: BehavioralFingerprint[];
  pairwise_comparisons: PairwiseDiversityEntry[];
  similarity_matrix: number[][];
  diversity_matrix: number[][];
  rejected_candidates: Array<{ candidate_id: string; name: string; reason: string }>;
  mean_diversity: number;
  all_distinct_passed: boolean;
  generated_at: string;
}

export interface TestRunSummary {
  command: string;
  exit_code?: number | null;
  passed: number;
  failed: number;
  skipped: number;
  total: number;
  failed_test_names: string[];
  passed_test_names: string[];
  duration_seconds: number;
  stdout: string;
  stderr: string;
}

export interface ProofEngineTaskResult {
  task_id: string;
  worktree_path: string;
  base_commit: string;
  patch_path: string;
  reference_patch: string;
  patch_applies_cleanly: boolean;
  patch_apply_log: string;
  changed_files: string[];
  feature_test_file: string;
  feature_test_code: string;
  feature_test_names: string[];
  regression_test_files: string[];
  regression_test_names: string[];
  feature_test_run: TestRunSummary;
  regression_test_run: TestRunSummary;
  traceability: Array<{ requirement_id: string; requirement_text: string; test_ids: string[]; status: string }>;
  mutants: Array<{
    mutant_id: string;
    file_path: string;
    line_number: number;
    mutation_type: string;
    original_code: string;
    mutated_code: string;
    status: string;
    detecting_tests: string[];
    duration_ms: number;
  }>;
  mutation_score?: number | null;
  killed_mutants: number;
  non_equivalent_mutants: number;
  generation_source: string;
  status: StageStatus;
  duration_seconds: number;
  error_message?: string | null;
}

export interface ValidationPassResult {
  mode: string;
  execution_backend: string;
  expected_reward: number;
  actual_reward?: number | null;
  reward_matched: boolean;
  feature_tests_passed: number;
  feature_tests_failed: number;
  feature_failure_reason_verified: boolean;
  regression_tests_passed: number;
  regression_tests_failed: number;
  environment_status: string;
  exit_code?: number | null;
  duration_seconds: number;
  logs: string;
  executed_at?: string | null;
}

export interface TrustGateTaskResult {
  task_id: string;
  package_dir: string;
  package_complete: boolean;
  package_checks: Array<{ name: string; passed: boolean; detail: string }>;
  nop: ValidationPassResult;
  oracle: ValidationPassResult;
  harbor_cli_executed: boolean;
  harbor_note: string;
  overall_passed: boolean;
  artifact_hashes: Record<string, string>;
}

export interface TaskSpec {
  task_id: string;
  title: string;
  base_commit: string;
  fingerprint: BehavioralFingerprint;
  instruction_md: string;
  requirements: string[];
  acceptance_criteria: string[];
  proof?: ProofEngineTaskResult | null;
  trustgate?: TrustGateTaskResult | null;
}

export interface KPIs {
  repository_status: string;
  repository_name?: string | null;
  base_commit?: string | null;
  analysis_progress_pct: number;
  completed_stages: number;
  total_stages: number;
  discovered_candidates: number;
  generated_tasks: number;
  target_tasks: number;
  proof_passed: number;
  nop_passed: number;
  oracle_passed: number;
  avg_mutation_score?: number | null;
  release_ready: boolean;
}

export interface PipelineState {
  run_id: string;
  repository?: RepositoryRecord | null;
  repodna?: RepoDNAReport | null;
  candidates: FeatureCandidate[];
  behaviorspace?: BehaviorSpaceReport | null;
  tasks: TaskSpec[];
  release_gate: {
    ready_for_release: boolean;
    gates: Array<{ name: string; passed: boolean; detail: string }>;
    evaluated_at: string;
  };
  stage_statuses: Record<string, StageStatus>;
  stage_timings: StageTiming[];
  events: LiveEvent[];
  manual_corrections: Array<Record<string, string>>;
  scoring_weights: Record<string, number>;
  updated_at: string;
}

export interface SystemHealth {
  repository_connected: boolean;
  repository_label: string;
  nvidia_api_configured: boolean;
  nvidia_api_verified: boolean;
  nvidia_model: string;
  nvidia_latency_ms?: number | null;
  nvidia_last_tokens?: Record<string, number> | null;
  nvidia_status_detail: string;
  docker_available: boolean;
  docker_detail: string;
  harbor_available: boolean;
  harbor_version?: string | null;
  harbor_detail: string;
}
