from __future__ import annotations

import ast
from pathlib import Path
from typing import Dict, List

from ..models import (
    CodeSymbol,
    ExistingBehavior,
    ExtensionPoint,
    TestMapping,
)


def extract_test_mappings(
    repo_path: Path, test_files: List[str], internal_modules: List[str]
) -> List[TestMapping]:
    """Map test files and test functions to the source modules they exercise."""
    mappings: List[TestMapping] = []
    short_mod_names = {m.split(".")[-1]: m for m in internal_modules}

    for rel in test_files:
        fpath = repo_path / rel
        test_names: List[str] = []
        covered: List[str] = []
        text = fpath.read_text(encoding="utf-8", errors="ignore")

        if rel.endswith(".py"):
            try:
                tree = ast.parse(text, filename=rel)
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                        test_names.append(node.name)
                    elif isinstance(node, ast.Import):
                        for alias in node.names:
                            for mod in internal_modules:
                                if alias.name == mod or alias.name.startswith(mod + ".") or mod.endswith("." + alias.name):
                                    if mod not in covered:
                                        covered.append(mod)
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        for mod in internal_modules:
                            if node.module == mod or node.module.startswith(mod + ".") or mod.endswith("." + node.module):
                                if mod not in covered:
                                    covered.append(mod)
            except SyntaxError:
                pass
        else:
            for short, mod in short_mod_names.items():
                if short and short in text and mod not in covered:
                    covered.append(mod)

        # Heuristic fallback by filename
        if not covered:
            stem = Path(rel).stem.replace("test_", "").replace("_test", "")
            for short, mod in short_mod_names.items():
                if stem and (stem in short or short in stem) and mod not in covered:
                    covered.append(mod)

        mappings.append(
            TestMapping(
                test_file=rel,
                test_names=test_names,
                covered_modules=covered,
            )
        )
    return mappings


def build_behavior_inventory(
    public_apis: List[CodeSymbol], test_mappings: List[TestMapping]
) -> List[ExistingBehavior]:
    """Summarize existing documented behaviors per module with test evidence."""
    by_module: Dict[str, List[CodeSymbol]] = {}
    for sym in public_apis:
        by_module.setdefault(sym.module, []).append(sym)

    tests_by_mod: Dict[str, List[str]] = {}
    for tm in test_mappings:
        for mod in tm.covered_modules:
            tests_by_mod.setdefault(mod, []).append(tm.test_file)

    behaviors: List[ExistingBehavior] = []
    for idx, (mod, syms) in enumerate(sorted(by_module.items()), start=1):
        documented = [s for s in syms if s.docstring]
        sample_names = [s.name for s in syms[:6]]
        first_doc = documented[0].docstring.splitlines()[0] if documented else f"Provides {', '.join(sample_names)}"
        behaviors.append(
            ExistingBehavior(
                id=f"EB{idx:03d}",
                title=f"{mod} ({len(syms)} public symbols)",
                summary=first_doc,
                module=mod,
                evidence_files=sorted({s.file_path for s in syms}),
                related_tests=sorted(set(tests_by_mod.get(mod, []))),
            )
        )
    return behaviors


def identify_extension_points(
    classes: List[CodeSymbol],
    functions: List[CodeSymbol],
    test_mappings: List[TestMapping],
) -> List[ExtensionPoint]:
    """Identify natural extension points in the codebase grounded in AST symbols."""
    tests_by_mod: Dict[str, List[str]] = {}
    for tm in test_mappings:
        for mod in tm.covered_modules:
            tests_by_mod.setdefault(mod, []).append(tm.test_file)

    extension_points: List[ExtensionPoint] = []
    seen = set()

    patterns = [
        ("config", ("config", "setting", "default", "env", "option", "profile", "context")),
        ("hook", ("callback", "hook", "invoke", "lifecycle", "setup", "cleanup", "enter", "exit", "middleware")),
        ("formatter", ("format", "render", "output", "echo", "print", "serialize", "export", "report")),
        ("validator", ("validate", "check", "parse", "convert", "verify", "policy", "rule", "guard")),
        ("registry", ("register", "command", "group", "plugin", "handler", "dispatch", "route", "add_")),
    ]

    all_symbols = [s for s in classes + functions if s.is_public]
    for sym in all_symbols:
        lower_text = f"{sym.name} {sym.signature} {sym.docstring}".lower()
        matched_kind = None
        for kind, keywords in patterns:
            if any(kw in lower_text for kw in keywords):
                matched_kind = kind
                break
        if matched_kind is None and sym.kind == "class":
            matched_kind = "base_class"
        if matched_kind is None:
            continue

        key = (sym.file_path, sym.name)
        if key in seen:
            continue
        seen.add(key)

        rationale = (
            f"{sym.kind.title()} `{sym.name}` in `{sym.file_path}` (L{sym.line_start}) "
            f"exposes {matched_kind} behavior: {sym.signature}"
        )
        extension_points.append(
            ExtensionPoint(
                id=f"EP{len(extension_points) + 1:03d}",
                name=f"{sym.name} ({matched_kind})",
                file_path=sym.file_path,
                line_start=sym.line_start,
                symbol=sym.name,
                kind=matched_kind,
                rationale=rationale,
                related_tests=sorted(set(tests_by_mod.get(sym.module, []))),
                confidence=0.92 if sym.docstring else 0.80,
            )
        )

    # Guarantee at least a few extension points from public classes/functions if sparse
    if len(extension_points) < 5:
        for sym in all_symbols:
            key = (sym.file_path, sym.name)
            if key in seen:
                continue
            seen.add(key)
            extension_points.append(
                ExtensionPoint(
                    id=f"EP{len(extension_points) + 1:03d}",
                    name=f"{sym.name} (public_api)",
                    file_path=sym.file_path,
                    line_start=sym.line_start,
                    symbol=sym.name,
                    kind="public_api",
                    rationale=f"Public {sym.kind} `{sym.name}` in `{sym.file_path}` (L{sym.line_start})",
                    related_tests=sorted(set(tests_by_mod.get(sym.module, []))),
                    confidence=0.75,
                )
            )
            if len(extension_points) >= 8:
                break

    return extension_points[:30]
