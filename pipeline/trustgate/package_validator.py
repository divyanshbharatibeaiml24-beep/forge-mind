from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Dict, List, Tuple

from ..models import PackageCheckItem, TaskSpec
from ..state_store import StateStore


def validate_package_completeness(pkg_dir: Path, task: TaskSpec) -> Tuple[bool, List[PackageCheckItem], Dict[str, str]]:
    """Deterministically verify Harbor 0.25.x package completeness, schema, and non-leakage."""
    checks: List[PackageCheckItem] = []
    hashes: Dict[str, str] = {}

    required_files = [
        "instruction.md",
        "solution/reference.patch",
        "tests/fail_to_pass.json",
        "tests/pass_to_pass.json",
        "tests/run_tests.sh",
        "environment/Dockerfile",
        "task.toml",
    ]
    missing = [f for f in required_files if not (pkg_dir / f).is_file()]
    checks.append(
        PackageCheckItem(
            name="Required Harbor structure",
            passed=len(missing) == 0,
            detail="All required files present." if not missing else f"Missing: {', '.join(missing)}",
        )
    )

    # Feature test files present
    ft_files = list((pkg_dir / "tests" / "feature_tests").glob("*")) if (pkg_dir / "tests" / "feature_tests").is_dir() else []
    checks.append(
        PackageCheckItem(
            name="Feature test artifacts",
            passed=len(ft_files) > 0,
            detail=f"{len(ft_files)} feature test file(s) present." if ft_files else "No feature tests found.",
        )
    )

    # task.toml valid TOML & 40-char commit SHA
    toml_ok = False
    toml_detail = "Missing task.toml"
    if (pkg_dir / "task.toml").is_file():
        try:
            parsed_toml = tomllib.loads((pkg_dir / "task.toml").read_text(encoding="utf-8"))
            sha = parsed_toml.get("repository", {}).get("base_commit", "")
            if len(sha) == 40 and sha == task.base_commit:
                toml_ok = True
                toml_detail = f"Valid TOML with matching 40-char SHA {sha[:10]}..."
            else:
                toml_detail = f"Invalid or mismatched base_commit in task.toml ({sha})"
        except Exception as exc:
            toml_detail = f"TOML parse error: {exc}"
    checks.append(PackageCheckItem(name="task.toml schema & 40-char commit", passed=toml_ok, detail=toml_detail))

    # fail_to_pass.json & pass_to_pass.json valid non-empty JSON
    f2p_ok = False
    f2p_detail = "Invalid"
    try:
        f2p_data = json.loads((pkg_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
        p2p_data = json.loads((pkg_dir / "tests" / "pass_to_pass.json").read_text(encoding="utf-8"))
        f2p_ok = isinstance(f2p_data, list) and len(f2p_data) > 0 and isinstance(p2p_data, list)
        f2p_detail = f"{len(f2p_data)} fail_to_pass IDs, {len(p2p_data)} pass_to_pass IDs."
    except Exception as exc:
        f2p_detail = f"JSON validation error: {exc}"
    checks.append(PackageCheckItem(name="fail_to_pass & pass_to_pass JSON", passed=f2p_ok, detail=f2p_detail))

    # instruction.md must not leak reference patch
    leak_ok = True
    leak_detail = "No solution patch or hidden test code leaked in instruction.md."
    if (pkg_dir / "instruction.md").is_file() and (pkg_dir / "solution" / "reference.patch").is_file():
        inst = (pkg_dir / "instruction.md").read_text(encoding="utf-8")
        patch = (pkg_dir / "solution" / "reference.patch").read_text(encoding="utf-8")
        if not patch.strip():
            leak_ok = False
            leak_detail = "solution/reference.patch is empty."
        elif "diff --git" in inst or "+++ b/" in inst:
            leak_ok = False
            leak_detail = "instruction.md contains raw patch diff markers."
    checks.append(PackageCheckItem(name="Non-leakage & non-empty patch", passed=leak_ok, detail=leak_detail))

    # Compute SHA-256 hashes of all package files
    for fpath in sorted(pkg_dir.rglob("*")):
        if fpath.is_file():
            rel = fpath.relative_to(pkg_dir).as_posix()
            hashes[rel] = StateStore.sha256_file(fpath)

    all_passed = all(c.passed for c in checks)
    return all_passed, checks, hashes
