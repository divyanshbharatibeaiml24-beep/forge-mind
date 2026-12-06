from __future__ import annotations

import ast
import json
import re
import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..commit_validator import run_native_tests
from ..llm_client import NvidiaClient
from ..models import (
    BehavioralDimension,
    ProofEngineTaskResult,
    RepoDNAReport,
    StageStatus,
    TaskSpec,
    TestRunSummary,
    TraceabilityLink,
)
from ..state_store import StateStore
from .mutation_validator import run_mutation_testing
from .regression_selector import select_regression_tests
from .worktree_utils import (
    capture_git_diff,
    create_clean_checkout,
    verify_patch_on_fresh_checkout,
)


LLM_IMPLEMENT_PROMPT = """You are a senior software engineer implementing a feature in a clean repository checkout.
Follow existing project conventions and use only native dependencies already present in the repository.
Return ONLY valid JSON with these exact keys:
{
  "implementation_files": {
    "relative/path/to/file.py": "complete updated or new file content"
  },
  "feature_test_file": "tests/test_forge_task.py",
  "feature_test_code": "complete pytest test file testing every acceptance criterion",
  "traceability": [
    {"requirement_index": 0, "test_names": ["test_name_1"]}
  ]
}
IMPORTANT:
- Do NOT put tests inside implementation_files; feature_test_file must be separate so reference.patch only contains implementation changes.
- Preserve all existing public behavior when the new feature is not invoked.
"""


def _detect_python_package_root(repo_path: Path, repodna: RepoDNAReport) -> Tuple[str, str]:
    """Return (package_dir_rel, import_pkg_name) for the target Python repository."""
    # Prefer src/<pkg>/__init__.py
    src_dir = repo_path / "src"
    if src_dir.is_dir():
        for child in sorted(src_dir.iterdir()):
            if child.is_dir() and (child / "__init__.py").exists() and not child.name.startswith("."):
                return f"src/{child.name}", child.name

    # Next check top-level <pkg>/__init__.py excluding tests/docs
    for child in sorted(repo_path.iterdir()):
        if (
            child.is_dir()
            and (child / "__init__.py").exists()
            and child.name not in {"tests", "test", "docs", "scripts", ".git"}
            and not child.name.startswith(".")
        ):
            return child.name, child.name

    # Fallback: directory of first source file
    if repodna.source_files:
        first = Path(repodna.source_files[0])
        parent = first.parent.as_posix()
        if parent and parent != ".":
            pkg_name = parent.replace("src/", "").replace("/", ".")
            return parent, pkg_name.split(".")[0]
    return "forge_ext", "forge_ext"


def _extract_test_functions(test_code: str) -> List[str]:
    names: List[str] = []
    try:
        tree = ast.parse(test_code)
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                names.append(node.name)
    except SyntaxError:
        for m in re.finditer(r"def\s+(test_[A-Za-z0-9_]+)\s*\(", test_code):
            names.append(m.group(1))
    return names


def _build_deterministic_python_feature(
    task: TaskSpec,
    pkg_dir: str,
    pkg_import: str,
) -> Tuple[Dict[str, str], str, str, List[TraceabilityLink]]:
    """Generate real, clean, dimension-specific Python implementation & pytest suite."""
    dim = task.fingerprint.category
    tid = task.task_id
    test_file = f"tests/test_forge_{tid}.py"

    if dim == BehavioralDimension.CONFIGURATION:
        mod_name = f"forge_profiles_{tid}"
        impl_path = f"{pkg_dir}/{mod_name}.py"
        impl_code = f'''"""FORGE-MIND {tid}: Context-aware configuration profile registry & precedence resolver."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, Mapping, Optional


class ProfileNotFoundError(LookupError):
    """Raised when a requested configuration profile is not registered."""


class ProfileRegistry:
    """Manages named configuration profiles with deterministic precedence resolution."""

    def __init__(self, base_defaults: Optional[Mapping[str, Any]] = None) -> None:
        self._defaults: Dict[str, Any] = deepcopy(dict(base_defaults or {{}}))
        self._profiles: Dict[str, Dict[str, Any]] = {{}}

    def register_profile(self, name: str, values: Mapping[str, Any]) -> None:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Profile name must be a non-empty string.")
        if not isinstance(values, Mapping):
            raise TypeError("Profile values must be a mapping.")
        self._profiles[name.strip()] = deepcopy(dict(values))

    def has_profile(self, name: str) -> bool:
        return name in self._profiles

    def list_profiles(self) -> list[str]:
        return sorted(self._profiles.keys())

    def resolve(
        self,
        profile_name: Optional[str] = None,
        explicit_overrides: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Resolve effective config: explicit_overrides > profile > base_defaults."""
        resolved: Dict[str, Any] = deepcopy(self._defaults)
        if profile_name is not None:
            if profile_name not in self._profiles:
                raise ProfileNotFoundError(f"Unknown configuration profile: {{profile_name!r}}")
            resolved.update(deepcopy(self._profiles[profile_name]))
        if explicit_overrides is not None:
            for key, value in explicit_overrides.items():
                if value is not None:
                    resolved[key] = deepcopy(value)
        return resolved

    def resolve_with_provenance(
        self,
        profile_name: Optional[str] = None,
        explicit_overrides: Optional[Mapping[str, Any]] = None,
    ) -> tuple[Dict[str, Any], Dict[str, str]]:
        resolved = deepcopy(self._defaults)
        provenance = {{k: "default" for k in resolved}}
        if profile_name is not None:
            if profile_name not in self._profiles:
                raise ProfileNotFoundError(f"Unknown configuration profile: {{profile_name!r}}")
            for k, v in self._profiles[profile_name].items():
                resolved[k] = deepcopy(v)
                provenance[k] = f"profile:{{profile_name}}"
        if explicit_overrides is not None:
            for k, v in explicit_overrides.items():
                if v is not None:
                    resolved[k] = deepcopy(v)
                    provenance[k] = "explicit_override"
        return resolved, provenance
'''
        test_code = f'''import pytest
from {pkg_import}.{mod_name} import ProfileNotFoundError, ProfileRegistry


def test_valid_profile_selection():
    reg = ProfileRegistry({{"timeout": 10, "retries": 1, "env": "dev"}})
    reg.register_profile("prod", {{"timeout": 60, "retries": 5}})
    cfg = reg.resolve(profile_name="prod")
    assert cfg["timeout"] == 60
    assert cfg["retries"] == 5
    assert cfg["env"] == "dev"


def test_explicit_override_precedence():
    reg = ProfileRegistry({{"timeout": 10, "mode": "safe"}})
    reg.register_profile("staging", {{"timeout": 30, "mode": "fast"}})
    cfg, prov = reg.resolve_with_provenance(
        profile_name="staging",
        explicit_overrides={{"timeout": 99, "mode": None}},
    )
    assert cfg["timeout"] == 99
    assert cfg["mode"] == "fast"
    assert prov["timeout"] == "explicit_override"
    assert prov["mode"] == "profile:staging"


def test_unknown_profile_raises_deterministic_error():
    reg = ProfileRegistry({{"timeout": 10}})
    with pytest.raises(ProfileNotFoundError):
        reg.resolve(profile_name="nonexistent")
    with pytest.raises(ValueError):
        reg.register_profile("   ", {{}})


def test_default_behavior_unchanged_without_profile():
    defaults = {{"timeout": 10, "nested": {{"a": 1}}}}
    reg = ProfileRegistry(defaults)
    cfg = reg.resolve()
    assert cfg == defaults
    cfg["nested"]["a"] = 999
    assert reg.resolve()["nested"]["a"] == 1
'''

    elif dim == BehavioralDimension.STATE_LIFECYCLE:
        mod_name = f"forge_lifecycle_{tid}"
        impl_path = f"{pkg_dir}/{mod_name}.py"
        impl_code = f'''"""FORGE-MIND {tid}: Scoped command/operation execution lifecycle hooks."""
from __future__ import annotations

from typing import Any, Callable, Dict, List


VALID_PHASES = ("before", "after", "on_error", "teardown")


class LifecycleHookManager:
    """Manages before, after, on_error, and LIFO teardown callbacks around an action."""

    def __init__(self) -> None:
        self._hooks: Dict[str, List[Callable[..., Any]]] = {{p: [] for p in VALID_PHASES}}

    def register_hook(self, phase: str, callback: Callable[..., Any]) -> None:
        if phase not in VALID_PHASES:
            raise ValueError(f"Unsupported lifecycle phase {{phase!r}}. Expected one of {{VALID_PHASES}}.")
        if not callable(callback):
            raise TypeError("Lifecycle callback must be callable.")
        self._hooks[phase].append(callback)

    def has_hooks(self) -> bool:
        return any(self._hooks[p] for p in VALID_PHASES)

    def execute(self, action: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        context: Dict[str, Any] = {{"args": args, "kwargs": kwargs, "trace": []}}
        for hook in self._hooks["before"]:
            context["trace"].append("before")
            hook(context)

        teardown_errors: List[Exception] = []
        primary_exc: OptionalException = None  # type: ignore[name-defined]
        result: Any = None
        try:
            result = action(*args, **kwargs)
            for hook in self._hooks["after"]:
                context["trace"].append("after")
                hook(context, result)
            return result
        except Exception as exc:
            primary_exc = exc
            for hook in self._hooks["on_error"]:
                context["trace"].append("on_error")
                hook(context, exc)
            raise
        finally:
            for hook in reversed(self._hooks["teardown"]):
                context["trace"].append("teardown")
                try:
                    hook(context)
                except Exception as td_exc:
                    teardown_errors.append(td_exc)
            if primary_exc is None and teardown_errors:
                raise teardown_errors[0]
'''
        # Fix OptionalException annotation cleanly
        impl_code = impl_code.replace("primary_exc: OptionalException = None  # type: ignore[name-defined]", "primary_exc: Any = None")
        test_code = f'''import pytest
from {pkg_import}.{mod_name} import LifecycleHookManager


def test_before_and_after_hooks_execute_in_order():
    events = []
    mgr = LifecycleHookManager()
    mgr.register_hook("before", lambda ctx: events.append(("before", ctx["args"])))
    mgr.register_hook("after", lambda ctx, res: events.append(("after", res)))
    out = mgr.execute(lambda x: x * 2, 21)
    assert out == 42
    assert events == [("before", (21,)), ("after", 42)]


def test_teardown_runs_lifo_even_on_exception():
    order = []
    mgr = LifecycleHookManager()
    mgr.register_hook("teardown", lambda ctx: order.append("td_1"))
    mgr.register_hook("teardown", lambda ctx: order.append("td_2"))
    mgr.register_hook("on_error", lambda ctx, exc: order.append(f"err:{{type(exc).__name__}}"))

    def boom():
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        mgr.execute(boom)
    assert order == ["err:RuntimeError", "td_2", "td_1"]


def test_invalid_phase_rejected():
    mgr = LifecycleHookManager()
    with pytest.raises(ValueError):
        mgr.register_hook("unknown_phase", lambda ctx: None)
    with pytest.raises(TypeError):
        mgr.register_hook("before", "not_callable")  # type: ignore[arg-type]


def test_baseline_execution_unchanged_with_no_hooks():
    mgr = LifecycleHookManager()
    assert mgr.has_hooks() is False
    assert mgr.execute(lambda a, b=3: a + b, 4, b=5) == 9
'''

    elif dim == BehavioralDimension.COMPOSITION_INTERACTION:
        mod_name = f"forge_middleware_{tid}"
        impl_path = f"{pkg_dir}/{mod_name}.py"
        impl_code = f'''"""FORGE-MIND {tid}: Composable onion-ordered middleware pipeline."""
from __future__ import annotations

from typing import Any, Callable, List


MiddlewareFn = Callable[[Callable[[Any], Any], Any], Any]


class MiddlewarePipeline:
    """Composes reusable middleware wrappers around a target handler."""

    def __init__(self) -> None:
        self._middlewares: List[MiddlewareFn] = []

    def use(self, middleware: MiddlewareFn) -> "MiddlewarePipeline":
        if not callable(middleware):
            raise TypeError("Middleware must be callable.")
        self._middlewares.append(middleware)
        return self

    def count(self) -> int:
        return len(self._middlewares)

    def compose(self, handler: Callable[[Any], Any]) -> Callable[[Any], Any]:
        if not callable(handler):
            raise TypeError("Target handler must be callable.")
        wrapped = handler
        for mw in reversed(self._middlewares):
            next_fn = wrapped

            def make_step(curr_mw: MiddlewareFn, curr_next: Callable[[Any], Any]) -> Callable[[Any], Any]:
                return lambda payload: curr_mw(curr_next, payload)

            wrapped = make_step(mw, next_fn)
        return wrapped

    def run(self, handler: Callable[[Any], Any], payload: Any) -> Any:
        return self.compose(handler)(payload)
'''
        test_code = f'''import pytest
from {pkg_import}.{mod_name} import MiddlewarePipeline


def test_onion_composition_order():
    trace = []
    pipe = MiddlewarePipeline()

    def mw1(nxt, val):
        trace.append("mw1_in")
        res = nxt(val + 1)
        trace.append("mw1_out")
        return res

    def mw2(nxt, val):
        trace.append("mw2_in")
        res = nxt(val * 10)
        trace.append("mw2_out")
        return res

    pipe.use(mw1).use(mw2)
    result = pipe.run(lambda v: v + 5, 2)
    assert result == 35
    assert trace == ["mw1_in", "mw2_in", "mw2_out", "mw1_out"]


def test_middleware_can_short_circuit():
    called = False
    pipe = MiddlewarePipeline()
    pipe.use(lambda nxt, val: "blocked" if val < 0 else nxt(val))

    def handler(val):
        nonlocal called
        called = True
        return val

    assert pipe.run(handler, -1) == "blocked"
    assert called is False


def test_empty_pipeline_preserves_handler_behavior():
    pipe = MiddlewarePipeline()
    assert pipe.count() == 0
    assert pipe.run(lambda x: x.upper(), "forge") == "FORGE"


def test_non_callable_middleware_raises_type_error():
    pipe = MiddlewarePipeline()
    with pytest.raises(TypeError):
        pipe.use(123)  # type: ignore[arg-type]
'''

    elif dim == BehavioralDimension.DATA_TRANSFORMATION:
        mod_name = f"forge_formatter_{tid}"
        impl_path = f"{pkg_dir}/{mod_name}.py"
        impl_code = f'''"""FORGE-MIND {tid}: Deterministic structured JSON/NDJSON/text diagnostic serializer."""
from __future__ import annotations

import datetime
import enum
import json
from pathlib import Path
from typing import Any, Dict, Iterable


VALID_FORMATS = ("text", "json", "ndjson")
SCHEMA_VERSION = "1.0"


def _json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return obj.as_posix()
    if isinstance(obj, (datetime.datetime, datetime.date)):
        return obj.isoformat()
    if isinstance(obj, enum.Enum):
        return obj.value
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    raise TypeError(f"Object of type {{type(obj).__name__}} is not JSON serializable")


def format_structured_output(
    payload: Any,
    output_format: str = "text",
    status: str = "ok",
    metadata: Dict[str, Any] | None = None,
) -> str:
    """Serialize payload deterministically as 'text', 'json', or 'ndjson'."""
    if output_format not in VALID_FORMATS:
        raise ValueError(f"Unsupported output format {{output_format!r}}. Valid formats: {{VALID_FORMATS}}")

    if output_format == "text":
        return str(payload)

    if output_format == "json":
        envelope = {{
            "schema_version": SCHEMA_VERSION,
            "status": status,
            "metadata": metadata or {{}},
            "payload": payload,
        }}
        return json.dumps(envelope, sort_keys=True, default=_json_default)

    # ndjson
    items: Iterable[Any]
    if isinstance(payload, (list, tuple)):
        items = payload
    else:
        items = [payload]

    lines = [
        json.dumps(
            {{"schema_version": SCHEMA_VERSION, "status": status, "item": item}},
            sort_keys=True,
            default=_json_default,
        )
        for item in items
    ]
    return "\\n".join(lines)
'''
        test_code = f'''import datetime
import enum
import json
from pathlib import Path
import pytest
from {pkg_import}.{mod_name} import format_structured_output


class Color(enum.Enum):
    CYAN = "cyan"


def test_json_format_contains_schema_version_and_sorted_keys():
    raw = format_structured_output({{"b": 2, "a": 1}}, output_format="json", metadata={{"run": 1}})
    parsed = json.loads(raw)
    assert parsed["schema_version"] == "1.0"
    assert parsed["status"] == "ok"
    assert parsed["payload"] == {{"a": 1, "b": 2}}


def test_ndjson_format_emits_one_object_per_line():
    raw = format_structured_output([{{"id": 1}}, {{"id": 2}}], output_format="ndjson")
    lines = raw.splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["item"] == {{"id": 1}}
    assert json.loads(lines[1])["item"] == {{"id": 2}}
    assert format_structured_output([], output_format="ndjson") == ""


def test_non_json_native_types_serialize_cleanly():
    dt = datetime.date(2026, 12, 6)
    raw = format_structured_output(
        {{"path": Path("a/b.py"), "date": dt, "color": Color.CYAN}},
        output_format="json",
    )
    parsed = json.loads(raw)
    assert parsed["payload"] == {{"path": "a/b.py", "date": "2026-12-06", "color": "cyan"}}


def test_invalid_format_rejected_and_text_preserves_baseline():
    assert format_structured_output("hello world") == "hello world"
    with pytest.raises(ValueError, match="Unsupported output format"):
        format_structured_output("hello", output_format="xml")
'''

    else:  # POLICY_CONTROL
        mod_name = f"forge_policy_{tid}"
        impl_path = f"{pkg_dir}/{mod_name}.py"
        impl_code = f'''"""FORGE-MIND {tid}: Declarative execution policy and dry-run constraint guard."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Sequence


class PolicyViolationError(RuntimeError):
    """Raised when one or more policy rules fail in enforce mode."""

    def __init__(self, violations: List[str]) -> None:
        self.violations = list(violations)
        super().__init__(f"Policy violations: {{', '.join(self.violations)}}")


@dataclass(frozen=True)
class PolicyRule:
    name: str
    predicate: Callable[[Any], bool]
    message: str = ""


@dataclass
class PolicyAuditResult:
    allowed: bool
    dry_run: bool
    checked_rules: List[str] = field(default_factory=list)
    violations: List[str] = field(default_factory=list)


class PolicyGuard:
    """Evaluates declarative PolicyRules in enforce or dry-run mode before target execution."""

    def __init__(self, rules: Sequence[PolicyRule] = (), fail_fast: bool = False) -> None:
        self._rules: List[PolicyRule] = list(rules)
        self._fail_fast = fail_fast

    def evaluate(self, payload: Any, dry_run: bool = False) -> PolicyAuditResult:
        checked: List[str] = []
        violations: List[str] = []
        for rule in self._rules:
            checked.append(rule.name)
            try:
                ok = bool(rule.predicate(payload))
            except Exception as exc:
                ok = False
                violations.append(f"{{rule.name}}: evaluation error ({{exc}})")
                if self._fail_fast:
                    break
                continue
            if not ok:
                msg = f"{{rule.name}}: {{rule.message}}" if rule.message else rule.name
                violations.append(msg)
                if self._fail_fast:
                    break

        allowed = len(violations) == 0
        if not allowed and not dry_run:
            raise PolicyViolationError(violations)
        return PolicyAuditResult(
            allowed=allowed,
            dry_run=dry_run,
            checked_rules=checked,
            violations=violations,
        )

    def execute(self, action: Callable[[Any], Any], payload: Any, dry_run: bool = False) -> Dict[str, Any]:
        audit = self.evaluate(payload, dry_run=dry_run)
        if dry_run:
            return {{"executed": False, "audit": audit, "result": None}}
        return {{"executed": True, "audit": audit, "result": action(payload)}}
'''
        test_code = f'''import pytest
from {pkg_import}.{mod_name} import PolicyGuard, PolicyRule, PolicyViolationError


def test_enforce_mode_blocks_violations_and_reports_all_rules():
    guard = PolicyGuard(
        rules=[
            PolicyRule("non_empty", lambda p: bool(p.get("name")), "name required"),
            PolicyRule("positive_count", lambda p: p.get("count", 0) > 0, "count must be > 0"),
        ],
        fail_fast=False,
    )
    with pytest.raises(PolicyViolationError) as exc_info:
        guard.execute(lambda p: p, {{"name": "", "count": 0}})
    assert len(exc_info.value.violations) == 2
    assert "non_empty" in exc_info.value.violations[0]


def test_dry_run_mode_audits_without_mutating_or_executing():
    called = False
    guard = PolicyGuard([PolicyRule("must_be_ready", lambda p: p.get("ready") is True)])

    def mutate(p):
        nonlocal called
        called = True
        p["mutated"] = True
        return p

    payload = {{"ready": False}}
    out = guard.execute(mutate, payload, dry_run=True)
    assert out["executed"] is False
    assert out["audit"].allowed is False
    assert out["audit"].dry_run is True
    assert called is False
    assert "mutated" not in payload


def test_empty_policy_guard_preserves_baseline_execution():
    guard = PolicyGuard()
    out = guard.execute(lambda p: p["x"] + 1, {{"x": 4}})
    assert out["executed"] is True
    assert out["audit"].allowed is True
    assert out["result"] == 5


def test_rule_exception_surfaces_rule_identifier():
    guard = PolicyGuard([PolicyRule("bad_rule", lambda p: 1 / 0)])
    audit = guard.evaluate({{}}, dry_run=True)
    assert audit.allowed is False
    assert "bad_rule" in audit.violations[0]
'''

    test_names = _extract_test_functions(test_code)
    traceability: List[TraceabilityLink] = []
    for idx, ac in enumerate(task.acceptance_criteria):
        mapped = [test_names[idx]] if idx < len(test_names) else (test_names[-1:] if test_names else [])
        traceability.append(
            TraceabilityLink(
                requirement_id=f"AC-{idx + 1}",
                requirement_text=ac,
                test_ids=[f"{test_file}::{tn}" for tn in mapped],
                status="unverified",
            )
        )

    return {impl_path: impl_code}, test_file, test_code, traceability


def _summarize_run(run, test_file_prefix: Optional[str] = None) -> TestRunSummary:
    passed_names: List[str] = []
    failed_names: List[str] = []
    combined = (run.stdout or "") + "\n" + (run.stderr or "")
    for line in combined.splitlines():
        s = line.strip()
        m_p = re.match(r"^([^\s]+::test_[^\s]+)\s+PASSED", s)
        if m_p:
            passed_names.append(m_p.group(1))
        m_f = re.match(r"^FAILED\s+([^\s]+)", s)
        if m_f:
            failed_names.append(m_f.group(1))
    return TestRunSummary(
        command=run.command,
        exit_code=run.exit_code,
        passed=run.passed_count,
        failed=run.failed_count,
        skipped=run.skipped_count,
        total=run.total_count,
        failed_test_names=failed_names,
        passed_test_names=passed_names,
        duration_seconds=run.duration_seconds,
        stdout=run.stdout,
        stderr=run.stderr,
    )


class ProofEngineBuilder:
    """Implements each task in an isolated worktree, generates tests, verifies patches, and runs AST mutations."""

    def __init__(self, store: StateStore, llm_client: NvidiaClient):
        self.store = store
        self.llm_client = llm_client

    def build_task(
        self,
        task_id: str,
        use_llm: bool = True,
        run_mutations: bool = True,
        custom_patch: Optional[str] = None,
        custom_test_code: Optional[str] = None,
    ) -> ProofEngineTaskResult:
        repo_rec = self.store.state.repository
        repodna = self.store.state.repodna
        if not repo_rec or not repodna:
            raise RuntimeError("Repository and RepoDNA are required before ProofEngine.")

        task = next((t for t in self.store.state.tasks if t.task_id == task_id), None)
        if not task:
            raise RuntimeError(f"Task '{task_id}' not found.")

        t0 = time.perf_counter()
        self.store.emit_event("PROOFENGINE", f"Creating isolated worktree at {repo_rec.base_commit[:10]}...", task_id=task_id)

        repo_path = Path(repo_rec.local_path)
        worktree_dir = self.store.workspaces_dir / f"wt_{repo_rec.repo_id}_{task_id}"
        create_clean_checkout(repo_path, repo_rec.base_commit, worktree_dir)

        impl_files: Dict[str, str] = {}
        test_file = f"tests/test_forge_{task_id}.py"
        test_code = ""
        traceability: List[TraceabilityLink] = []
        gen_source = "deterministic"

        if custom_patch is not None:
            # Apply user-edited patch directly
            patch_tmp = worktree_dir / ".custom.patch"
            patch_tmp.write_text(custom_patch, encoding="utf-8")
            import subprocess
            proc = subprocess.run(["git", "apply", str(patch_tmp)], cwd=str(worktree_dir), capture_output=True, text=True)
            patch_tmp.unlink(missing_ok=True)
            if proc.returncode != 0:
                raise RuntimeError(f"Custom patch failed to apply: {proc.stderr}")
            gen_source = "manual_edit"
            if custom_test_code is not None:
                test_code = custom_test_code
            elif task.proof and task.proof.feature_test_code:
                test_file = task.proof.feature_test_file or test_file
                test_code = task.proof.feature_test_code
        else:
            pkg_dir, pkg_import = _detect_python_package_root(worktree_dir, repodna)
            if use_llm and self.llm_client.config.is_configured:
                try:
                    prompt = (
                        f"Repository: {repo_rec.repository_name} ({repo_rec.language} / {repo_rec.test_framework})\n"
                        f"Package root: {pkg_dir} (import as `{pkg_import}`)\n"
                        f"Base commit: {repo_rec.base_commit}\n\n"
                        f"Task Specification:\n{task.instruction_md}"
                    )
                    parsed, meta = self.llm_client.chat_json(LLM_IMPLEMENT_PROMPT, prompt)
                    if isinstance(parsed, dict) and parsed.get("implementation_files") and parsed.get("feature_test_code"):
                        impl_files = {str(k): str(v) for k, v in parsed["implementation_files"].items()}
                        test_file = str(parsed.get("feature_test_file") or test_file)
                        test_code = str(parsed["feature_test_code"])
                        gen_source = "nvidia_llm"
                        t_names = _extract_test_functions(test_code)
                        raw_trace = parsed.get("traceability", [])
                        for idx, ac in enumerate(task.acceptance_criteria):
                            mapped = []
                            for tr in raw_trace:
                                if tr.get("requirement_index") == idx:
                                    mapped = [str(x) for x in tr.get("test_names", [])]
                            if not mapped and idx < len(t_names):
                                mapped = [t_names[idx]]
                            traceability.append(
                                TraceabilityLink(
                                    requirement_id=f"AC-{idx + 1}",
                                    requirement_text=ac,
                                    test_ids=[f"{test_file}::{tn}" for tn in mapped],
                                )
                            )
                        self.store.emit_event(
                            "PROOFENGINE",
                            f"NVIDIA LLM ({meta['model']}) synthesized patch & feature tests in {meta['latency_ms']} ms.",
                            task_id=task_id,
                        )
                except Exception as exc:
                    self.store.emit_event(
                        "PROOFENGINE",
                        f"LLM synthesis failed ({exc}); using deterministic Python extension synthesis.",
                        level="warning",
                        task_id=task_id,
                    )
                    impl_files = {}

            if not impl_files:
                impl_files, test_file, test_code, traceability = _build_deterministic_python_feature(
                    task, pkg_dir, pkg_import
                )
                gen_source = "deterministic"

            # Write ONLY implementation files before capturing reference.patch
            for rel_p, content in impl_files.items():
                target_p = worktree_dir / rel_p
                target_p.parent.mkdir(parents=True, exist_ok=True)
                target_p.write_text(content, encoding="utf-8")

        # Capture clean unified git diff for solution/reference.patch
        reference_patch = custom_patch if custom_patch is not None else capture_git_diff(worktree_dir)
        changed_files = sorted(impl_files.keys()) if impl_files else []
        if not changed_files:
            for line in reference_patch.splitlines():
                if line.startswith("+++ b/"):
                    changed_files.append(line[6:].strip())

        # Save patch artifact & verify it applies cleanly on a brand-new checkout of base_commit
        patch_dir = self.store.analysis_dir / "patches"
        patch_dir.mkdir(parents=True, exist_ok=True)
        patch_path = patch_dir / f"{task_id}_reference.patch"
        patch_path.write_text(reference_patch, encoding="utf-8")

        applies_cleanly, apply_log = verify_patch_on_fresh_checkout(
            repo_path, repo_rec.base_commit, reference_patch, self.store.workspaces_dir / f"verify_{task_id}"
        )

        # Now write feature tests into the worktree and execute them
        ft_path = worktree_dir / test_file
        ft_path.parent.mkdir(parents=True, exist_ok=True)
        ft_path.write_text(test_code, encoding="utf-8")
        feature_test_names = _extract_test_functions(test_code)

        self.store.emit_event("PROOFENGINE", f"Running feature tests ({test_file})...", task_id=task_id)
        ft_run_raw = run_native_tests(
            worktree_dir,
            language=repo_rec.language,
            test_framework=repo_rec.test_framework,
            test_targets=[test_file],
        )
        ft_summary = _summarize_run(ft_run_raw)

        # Update traceability pass/fail status from real test execution
        failed_set = set(ft_summary.failed_test_names)
        passed_set = set(ft_summary.passed_test_names)
        for tr in traceability:
            if not tr.test_ids:
                tr.status = "unverified"
            elif any(tid in failed_set for tid in tr.test_ids):
                tr.status = "failed"
            elif any(tid in passed_set for tid in tr.test_ids) or (ft_summary.exit_code == 0 and ft_summary.passed > 0):
                tr.status = "passed"
            else:
                tr.status = "unverified"

        # Select & execute regression tests
        reg_files, reg_names = select_regression_tests(changed_files, repodna)
        self.store.emit_event(
            "PROOFENGINE",
            f"Running {len(reg_files)} regression test file(s)...",
            task_id=task_id,
        )
        reg_run_raw = run_native_tests(
            worktree_dir,
            language=repo_rec.language,
            test_framework=repo_rec.test_framework,
            test_targets=reg_files if reg_files else None,
        )
        reg_summary = _summarize_run(reg_run_raw)

        # Run real AST mutation testing
        mutants = []
        mut_score = None
        killed = 0
        non_eq = 0
        if run_mutations and applies_cleanly and ft_summary.exit_code == 0:
            self.store.emit_event("PROOFENGINE", "Running AST mutation validation on reference implementation...", task_id=task_id)
            mutants, mut_score, killed, non_eq = run_mutation_testing(
                worktree_dir=worktree_dir,
                changed_files=changed_files,
                feature_test_rel=test_file,
                language=repo_rec.language,
                test_framework=repo_rec.test_framework,
                max_mutants=4,
            )

        dur = round(time.perf_counter() - t0, 3)
        all_ok = (
            applies_cleanly
            and ft_summary.exit_code == 0
            and ft_summary.passed > 0
            and reg_summary.exit_code == 0
        )
        status = StageStatus.PASSED if all_ok else StageStatus.FAILED

        proof = ProofEngineTaskResult(
            task_id=task_id,
            worktree_path=str(worktree_dir),
            base_commit=repo_rec.base_commit,
            patch_path=str(patch_path),
            reference_patch=reference_patch,
            patch_applies_cleanly=applies_cleanly,
            patch_apply_log=apply_log,
            changed_files=changed_files,
            feature_test_file=test_file,
            feature_test_code=test_code,
            feature_test_names=feature_test_names,
            regression_test_files=reg_files,
            regression_test_names=reg_names,
            feature_test_run=ft_summary,
            regression_test_run=reg_summary,
            traceability=traceability,
            mutants=mutants,
            mutation_score=mut_score,
            killed_mutants=killed,
            non_equivalent_mutants=non_eq,
            generation_source=gen_source,
            status=status,
            duration_seconds=dur,
            error_message=None if all_ok else "Feature or regression tests failed or patch did not apply cleanly.",
        )

        task.proof = proof
        self.store.save()
        self.store.emit_event(
            "PROOFENGINE",
            f"{task_id} ProofEngine {status.value.upper()}: "
            f"feature {ft_summary.passed}/{ft_summary.total} passed, "
            f"regression {reg_summary.passed}/{reg_summary.total} passed, "
            f"mutation score {mut_score if mut_score is not None else 'N/A'}%.",
            level="success" if all_ok else "error",
            task_id=task_id,
            duration_ms=dur * 1000.0,
        )
        return proof

    def build_all(self, use_llm: bool = True, run_mutations: bool = True) -> List[ProofEngineTaskResult]:
        if len(self.store.state.tasks) != 5:
            raise RuntimeError("Exactly 5 BehaviorSpace tasks are required before running ProofEngine.")
        self.store.set_stage_status("proofengine", StageStatus.RUNNING, "Building & testing 5 isolated task worktrees")
        results: List[ProofEngineTaskResult] = []
        for task in self.store.state.tasks:
            results.append(self.build_task(task.task_id, use_llm=use_llm, run_mutations=run_mutations))

        all_passed = all(r.status == StageStatus.PASSED for r in results)
        self.store.set_stage_status(
            "proofengine",
            StageStatus.PASSED if all_passed else StageStatus.FAILED,
            f"{sum(1 for r in results if r.status == StageStatus.PASSED)}/5 tasks proven",
        )
        return results
