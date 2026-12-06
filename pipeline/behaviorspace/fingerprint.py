from __future__ import annotations

import re
from typing import List

from ..models import BehavioralDimension, BehavioralFingerprint, FeatureCandidate


def _derive_io_and_rules(candidate: FeatureCandidate) -> dict:
    cat = candidate.category
    comp_label = candidate.components[0] if candidate.components else "target_component"
    if cat == BehavioralDimension.CONFIGURATION:
        return {
            "primary_behavior": f"profile_configuration_resolution:{comp_label}",
            "inputs": ["profile_name: str", "overrides: Mapping[str, Any]", "defaults: Mapping[str, Any]"],
            "outputs": ["resolved_config: dict[str, Any]", "provenance_map: dict[str, str]"],
            "rules": ["explicit_overrides > active_profile > base_defaults", "unknown_profile_rejected"],
            "state_changes": ["non_mutating_effective_config_snapshot"],
            "interactions": candidate.components + ["config_registry"],
            "error_handling": ["Raise ValueError/LookupError for unknown or malformed profiles"],
        }
    if cat == BehavioralDimension.STATE_LIFECYCLE:
        return {
            "primary_behavior": f"scoped_lifecycle_hooks:{comp_label}",
            "inputs": ["phase: Literal['before','after','teardown','on_error']", "callback: Callable"],
            "outputs": ["execution_result: Any", "lifecycle_trace: list[str]"],
            "rules": ["before_runs_fifo", "teardown_runs_lifo_always", "invalid_phase_rejected"],
            "state_changes": ["hook_registry_mutation", "invocation_lifecycle_state_transitions"],
            "interactions": candidate.components + ["lifecycle_manager"],
            "error_handling": ["Reject unknown lifecycle phases; preserve primary exception on teardown"],
        }
    if cat == BehavioralDimension.COMPOSITION_INTERACTION:
        return {
            "primary_behavior": f"composable_middleware_chain:{comp_label}",
            "inputs": ["middlewares: Sequence[Callable[[Callable, Any], Any]]", "payload: Any"],
            "outputs": ["transformed_result: Any"],
            "rules": ["onion_composition_order", "short_circuit_supported", "empty_chain_identity"],
            "state_changes": ["pipeline_chain_registration"],
            "interactions": candidate.components + ["middleware_chain", "downstream_handler"],
            "error_handling": ["Raise TypeError on non-callable middleware; propagate handler errors cleanly"],
        }
    if cat == BehavioralDimension.DATA_TRANSFORMATION:
        return {
            "primary_behavior": f"structured_output_serialization:{comp_label}",
            "inputs": ["data: Any", "output_format: Literal['text','json','ndjson']"],
            "outputs": ["serialized_payload: str", "schema_envelope: dict"],
            "rules": ["deterministic_key_sorting", "schema_version_present", "invalid_format_rejected"],
            "state_changes": ["pure_transformation_no_side_effects"],
            "interactions": candidate.components + ["serializer_registry"],
            "error_handling": ["Raise ValueError on unsupported format; safely coerce Path/datetime/Enum"],
        }
    return {
        "primary_behavior": f"declarative_policy_guard:{comp_label}",
        "inputs": ["rules: Sequence[PolicyRule]", "target_payload: Any", "dry_run: bool"],
        "outputs": ["audit_report: PolicyAuditResult"],
        "rules": ["evaluate_all_before_execution", "enforce_blocks_violation", "dry_run_never_mutates"],
        "state_changes": ["audit_trail_recorded_without_target_mutation_on_deny"],
        "interactions": candidate.components + ["policy_evaluator", "guard_hook"],
        "error_handling": ["Raise PolicyViolationError with violated rule names in enforce mode"],
    }


def build_fingerprint(candidate: FeatureCandidate, task_id: str) -> BehavioralFingerprint:
    derived = _derive_io_and_rules(candidate)
    # Enrich with candidate-specific phrases so fingerprints reflect real candidate details
    ac_slugs = [re.sub(r"[^a-z0-9_]+", "_", ac.lower()).strip("_")[:48] for ac in candidate.acceptance_criteria[:3]]
    rules = list(dict.fromkeys(derived["rules"] + [s for s in ac_slugs if s]))

    return BehavioralFingerprint(
        task_id=task_id,
        candidate_id=candidate.candidate_id,
        feature_title=candidate.name,
        category=candidate.category,
        primary_behavior=derived["primary_behavior"],
        inputs=derived["inputs"],
        outputs=derived["outputs"],
        rules=rules,
        state_changes=derived["state_changes"],
        interactions=list(dict.fromkeys(derived["interactions"])),
        error_handling=derived["error_handling"] + candidate.edge_cases[:2],
        compatibility_requirements=[
            "Existing public API signatures remain backward-compatible when the new feature is not invoked.",
            "All baseline regression tests must continue passing without modification.",
        ],
        acceptance_criteria=candidate.acceptance_criteria,
        novelty_status=candidate.novelty_status,
    )
