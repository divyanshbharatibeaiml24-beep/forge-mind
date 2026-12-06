from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..llm_client import NvidiaClient
from ..models import (
    BehavioralDimension,
    ExtensionPoint,
    FeatureCandidate,
    NoveltyStatus,
    RepoDNAReport,
    StageStatus,
)
from ..state_store import StateStore
from .feasibility_scorer import score_and_rank
from .novelty_checker import NoveltyChecker


BLUEPRINT_DISCOVERY_PROMPT = """You are a senior software architect using FORGE-MIND.
Propose practical new feature-development opportunities based ONLY on the supplied repository analysis.
Features must:
1. Extend existing functionality grounded in the provided extension points and files.
2. Be absent from the selected base commit (never propose already-implemented features).
3. Be achievable within the repository's native language and architecture.
4. Have observable, deterministically testable behavior. Bug-fix-only tasks are prohibited.
5. Cover diverse behavioral dimensions: configuration, state_lifecycle, composition_interaction, data_transformation, policy_control.

Return a JSON array of 7 candidate objects with exact keys:
- name (string)
- category (one of: configuration, state_lifecycle, composition_interaction, data_transformation, policy_control)
- problem (string)
- use_case (string)
- new_observable_behavior (string)
- components (array of module/class names from the evidence)
- source_references (array of file_path:line strings from the evidence)
- extension_point_id (string from the evidence)
- acceptance_criteria (array of 3-5 measurable criteria)
- edge_cases (array of 2-4 edge cases)
- regression_surface (array of existing modules/tests affected)
- complexity (low | medium | high)
"""


def _coerce_dimension(raw: str, idx: int) -> BehavioralDimension:
    val = (raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    for dim in BehavioralDimension:
        if dim.value == val:
            return dim
    dims = list(BehavioralDimension)
    return dims[idx % len(dims)]


def _build_deterministic_candidates(repodna: RepoDNAReport) -> List[FeatureCandidate]:
    """Generate repository-grounded candidate features directly from RepoDNA extension points & public APIs."""
    eps = repodna.extension_points
    apis = repodna.public_apis
    modules = [m["module"] for m in repodna.modules]
    fallback_file = repodna.source_files[0] if repodna.source_files else "README.md"

    def pick_ep(preferred_kinds: List[str], idx: int) -> Optional[ExtensionPoint]:
        for ep in eps:
            if ep.kind in preferred_kinds:
                return ep
        return eps[idx % len(eps)] if eps else None

    blueprints = [
        {
            "category": BehavioralDimension.CONFIGURATION,
            "kinds": ["config", "base_class"],
            "name_tpl": "Named Configuration Profile Precedence for {sym}",
            "problem": "Users executing workflows across dev, staging, and production lack declarative profile overrides.",
            "use_case": "Load named configuration profiles with deterministic precedence (explicit args > profile > defaults) in {mod}.",
            "behavior": "Introduce a profile registry and resolver attached to {sym} that merges named profile dictionaries without mutating global defaults.",
            "ac": [
                "Registering and selecting a valid named profile applies its configured parameter values.",
                "Explicit caller arguments override values supplied by the active configuration profile.",
                "Selecting an unknown profile raises a deterministic ValueError or LookupError.",
                "Existing calls without a profile specified behave identically to the baseline.",
            ],
            "edge": [
                "Empty profile dictionary falls back cleanly to existing defaults.",
                "Unknown keys or malformed profile mapping triggers strict validation error.",
            ],
        },
        {
            "category": BehavioralDimension.STATE_LIFECYCLE,
            "kinds": ["hook", "registry"],
            "name_tpl": "Scoped Execution Lifecycle Hooks for {sym}",
            "problem": "Callers have no structured before/after/on-error lifecycle hooks around {sym} execution.",
            "use_case": "Attach deterministic setup, teardown, and error-notification callbacks to {sym} invocations with guaranteed cleanup.",
            "behavior": "Add register_lifecycle_hook(phase, callback) and scoped execution tracking ensuring teardown hooks run in LIFO order even on exceptions.",
            "ac": [
                "Before-execution hooks run prior to the main action and receive execution context.",
                "After-execution hooks run on successful completion with result metadata.",
                "Teardown/finally hooks always execute in reverse registration order even when an exception occurs.",
                "Default execution with no registered hooks introduces zero behavioral changes.",
            ],
            "edge": [
                "Invalid lifecycle phase name is rejected immediately on registration.",
                "Exception inside a teardown hook does not mask the primary exception silently.",
            ],
        },
        {
            "category": BehavioralDimension.COMPOSITION_INTERACTION,
            "kinds": ["registry", "hook", "base_class"],
            "name_tpl": "Composable Middleware Pipeline Around {sym}",
            "problem": "Cross-cutting transformations and guards cannot be composed cleanly across {mod} invocations.",
            "use_case": "Compose multiple reusable middleware wrappers around {sym} that inspect or enrich inputs and outputs in deterministic order.",
            "behavior": "Provide a composable chain mechanism allowing ordered middleware functions (next_fn, payload) -> result to wrap {sym} cleanly.",
            "ac": [
                "Single and multiple middleware functions execute in deterministic onion order (first registered runs outer).",
                "Middleware can short-circuit execution or transform input/output payloads.",
                "Unwrapping or passing an empty middleware chain preserves baseline behavior.",
            ],
            "edge": [
                "Non-callable middleware entry raises TypeError on composition.",
                "Middleware failure propagates cleanly without corrupting shared state.",
            ],
        },
        {
            "category": BehavioralDimension.DATA_TRANSFORMATION,
            "kinds": ["formatter", "public_api"],
            "name_tpl": "Structured JSON/NDJSON Diagnostic Output Formatter for {sym}",
            "problem": "Automated CI/CD tools consuming {mod} output struggle to parse unstructured human-readable text.",
            "use_case": "Emit deterministic machine-readable JSON or NDJSON envelopes with schema version and metadata from {sym}.",
            "behavior": "Add a structured output serializer supporting 'text', 'json', and 'ndjson' modes with deterministic key ordering and ISO timestamps.",
            "ac": [
                "JSON mode emits valid, parseable JSON containing status, payload, and schema_version fields.",
                "NDJSON mode emits one valid JSON object per line for iterable items.",
                "Unsupported output format specifier raises a clear ValueError listing valid formats.",
                "Default 'text' format produces exact baseline output.",
            ],
            "edge": [
                "Non-JSON-native objects (Path, datetime, Enum) serialize deterministically without TypeError.",
                "Empty collections emit valid empty array or zero lines in NDJSON mode.",
            ],
        },
        {
            "category": BehavioralDimension.POLICY_CONTROL,
            "kinds": ["validator", "config"],
            "name_tpl": "Declarative Execution Policy & Rate/Constraint Guard for {sym}",
            "problem": "Operations in {mod} lack reusable policy predicates to enforce bounds, allowlists, or dry-run constraints before side effects.",
            "use_case": "Attach declarative PolicyRule objects evaluated before {sym} executes, supporting enforce and dry-run audit modes.",
            "behavior": "Introduce PolicyRule evaluation with deterministic violation reporting, dry-run simulation mode, and fail-fast vs collect-all violation modes.",
            "ac": [
                "All attached PolicyRules are evaluated before executing the guarded operation.",
                "In enforce mode, policy violations raise a PolicyViolationError with structured rule names.",
                "In dry-run mode, policy checks return a structured audit report without mutating state.",
                "Empty policy set imposes no restrictions and preserves existing behavior.",
            ],
            "edge": [
                "Multiple failing rules in collect-all mode report every violated rule deterministically.",
                "Rule predicate raising an unexpected error is surfaced with rule identifier.",
            ],
        },
        {
            "category": BehavioralDimension.CONFIGURATION,
            "kinds": ["config", "validator"],
            "name_tpl": "Environment & Secret-Redacting Snapshot Exporter for {mod}",
            "problem": "Debugging configuration state in {mod} risks leaking sensitive keys or lacks an inspectable provenance dump.",
            "use_case": "Export effective configuration provenance with automatic redaction of sensitive keys (token, key, secret, password).",
            "behavior": "Provide an inspect_effective_config() helper returning source origin per key while masking sensitive fields.",
            "ac": [
                "Snapshot includes every active configuration key and its origin source.",
                "Keys matching sensitive patterns are replaced with '***REDACTED***'.",
                "Snapshot export is read-only and does not alter runtime configuration.",
            ],
            "edge": [
                "Nested dictionaries and lists are recursively redacted.",
                "Custom redaction patterns can be supplied by caller.",
            ],
        },
        {
            "category": BehavioralDimension.DATA_TRANSFORMATION,
            "kinds": ["formatter", "validator"],
            "name_tpl": "Deterministic Diff & Dry-Run Change Preview for {sym}",
            "problem": "Users applying updates through {mod} cannot preview exact state/field changes before committing.",
            "use_case": "Generate a structured before/after diff summary prior to applying mutations in {sym}.",
            "behavior": "Add preview_changes() returning added, removed, and modified entries without mutating target state.",
            "ac": [
                "Identical before/after inputs report zero changes.",
                "Modified, added, and removed fields appear under distinct structured sections.",
                "Preview execution leaves original target object completely unmodified.",
            ],
            "edge": [
                "Deeply nested mappings produce dotted-path change entries.",
                "None and boolean false values are distinguished from missing keys.",
            ],
        },
    ]

    candidates: List[FeatureCandidate] = []
    for idx, bp in enumerate(blueprints):
        ep = pick_ep(bp["kinds"], idx)
        sym_name = ep.symbol if ep else (apis[idx % len(apis)].name if apis else "core_engine")
        file_ref = f"{ep.file_path}:L{ep.line_start}" if ep else fallback_file
        mod_name = (
            ep.file_path.replace("src/", "").replace("/", ".").replace(".py", "")
            if ep
            else (modules[idx % len(modules)] if modules else repodna.repository)
        )
        reg_tests = ep.related_tests if ep and ep.related_tests else [tm.test_file for tm in repodna.existing_tests[:2]]

        candidates.append(
            FeatureCandidate(
                candidate_id=f"FC{idx + 1:03d}",
                name=bp["name_tpl"].format(sym=sym_name, mod=mod_name),
                category=bp["category"],
                problem=bp["problem"].format(sym=sym_name, mod=mod_name),
                use_case=bp["use_case"].format(sym=sym_name, mod=mod_name),
                new_observable_behavior=bp["behavior"].format(sym=sym_name, mod=mod_name),
                components=[sym_name, mod_name],
                source_references=[file_ref],
                extension_point_id=ep.id if ep else None,
                acceptance_criteria=bp["ac"],
                edge_cases=bp["edge"],
                regression_surface=reg_tests or [mod_name],
                complexity="medium" if idx % 2 == 0 else "low",
                novelty_status=NoveltyStatus.PENDING,
                generation_source="deterministic",
            )
        )
    return candidates


class FeatureDiscoveryEngine:
    """NeedFinder: discovers repository-grounded feature candidates, validates novelty, and scores them."""

    def __init__(self, store: StateStore, llm_client: NvidiaClient):
        self.store = store
        self.llm_client = llm_client
        self.novelty_checker = NoveltyChecker(store)

    def discover(self, use_llm: bool = True) -> List[FeatureCandidate]:
        repo_rec = self.store.state.repository
        repodna = self.store.state.repodna
        if not repo_rec or not repodna:
            raise RuntimeError("Load a repository and run RepoDNA analysis before NeedFinder.")

        t0 = time.perf_counter()
        self.store.set_stage_status("needfinder", StageStatus.RUNNING, "Discovering grounded feature candidates")
        self.store.emit_event("NEEDFINDER", "Generating repository-grounded feature candidates...")

        candidates: List[FeatureCandidate] = []
        used_source = "deterministic"

        if use_llm and self.llm_client.config.is_configured:
            try:
                evidence = {
                    "repository": repodna.repository,
                    "language": repodna.language,
                    "test_framework": repodna.test_framework,
                    "base_commit": repodna.base_commit,
                    "modules": repodna.modules[:15],
                    "public_apis": [
                        {
                            "name": s.name,
                            "file": s.file_path,
                            "line": s.line_start,
                            "signature": s.signature,
                            "docstring": s.docstring[:140],
                        }
                        for s in repodna.public_apis[:25]
                    ],
                    "extension_points": [ep.model_dump() for ep in repodna.extension_points[:12]],
                    "existing_features": [ef.model_dump() for ef in repodna.existing_features[:10]],
                }
                user_prompt = f"Repository Evidence JSON:\n{json.dumps(evidence, indent=2)}"
                parsed, meta = self.llm_client.chat_json(BLUEPRINT_DISCOVERY_PROMPT, user_prompt)
                if isinstance(parsed, dict) and "candidates" in parsed:
                    parsed = parsed["candidates"]
                if isinstance(parsed, list) and len(parsed) >= 5:
                    used_source = "nvidia_llm"
                    for idx, item in enumerate(parsed[:10], start=1):
                        candidates.append(
                            FeatureCandidate(
                                candidate_id=f"FC{idx:03d}",
                                name=str(item.get("name", f"Feature Candidate {idx}")),
                                category=_coerce_dimension(str(item.get("category", "")), idx - 1),
                                problem=str(item.get("problem", "")),
                                use_case=str(item.get("use_case", "")),
                                new_observable_behavior=str(item.get("new_observable_behavior", "")),
                                components=[str(x) for x in item.get("components", [])],
                                source_references=[str(x) for x in item.get("source_references", [])],
                                extension_point_id=item.get("extension_point_id"),
                                acceptance_criteria=[str(x) for x in item.get("acceptance_criteria", [])],
                                edge_cases=[str(x) for x in item.get("edge_cases", [])],
                                regression_surface=[str(x) for x in item.get("regression_surface", [])],
                                complexity=str(item.get("complexity", "medium")),
                                novelty_status=NoveltyStatus.PENDING,
                                generation_source="nvidia_llm",
                            )
                        )
                    self.store.emit_event(
                        "NEEDFINDER",
                        f"NVIDIA LLM ({meta['model']}) proposed {len(candidates)} grounded candidates in {meta['latency_ms']} ms.",
                        level="info",
                    )
            except Exception as exc:
                self.store.emit_event(
                    "NEEDFINDER",
                    f"NVIDIA LLM discovery failed ({exc}); falling back to deterministic RepoDNA extension-point analysis.",
                    level="warning",
                )
                candidates = []

        if not candidates:
            candidates = _build_deterministic_candidates(repodna)
            used_source = "deterministic"

        self.store.state.candidates = candidates
        # Immediately run Novelty Validator & Feasibility Scorer so all metrics are real & deterministic
        self.novelty_checker.validate_all()
        score_and_rank(self.store.state.candidates, self.store.state.scoring_weights)

        out_path = self.store.analysis_dir / "needfinder_candidates.json"
        out_path.write_text(
            json.dumps([c.model_dump() for c in self.store.state.candidates], indent=2),
            encoding="utf-8",
        )

        dur = round((time.perf_counter() - t0) * 1000.0, 2)
        self.store.set_stage_status(
            "needfinder",
            StageStatus.PASSED,
            f"{len(self.store.state.candidates)} candidates ({used_source})",
        )
        self.store.emit_event(
            "NEEDFINDER",
            f"Discovered and scored {len(self.store.state.candidates)} feature candidates ({used_source}).",
            level="success",
            duration_ms=dur,
        )
        return self.store.state.candidates
