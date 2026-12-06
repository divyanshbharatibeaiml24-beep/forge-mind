from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Dict, List

from ..models import (
    CodeSymbol,
    DependencyEdge,
    RepoDNAReport,
    StageStatus,
)
from ..repository_manager import IGNORE_DIRS
from ..state_store import StateStore
from .ast_parser import parse_generic_source_file, parse_python_file
from .behavior_inventory import (
    build_behavior_inventory,
    extract_test_mappings,
    identify_extension_points,
)
from .dependency_graph import build_dependency_graph


SOURCE_EXTS = {".py", ".ts", ".tsx", ".js", ".jsx", ".cpp", ".cc", ".hpp", ".h"}
DOC_EXTS = {".md", ".rst", ".txt"}
CONFIG_NAMES = {
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "requirements.txt",
    "package.json",
    "tsconfig.json",
    "CMakeLists.txt",
    "pytest.ini",
    "Dockerfile",
}


def _build_directory_tree(repo_path: Path, max_depth: int = 5) -> Dict[str, Any]:
    def walk_node(current: Path, depth: int) -> Dict[str, Any]:
        rel = "." if current == repo_path else current.relative_to(repo_path).as_posix()
        node: Dict[str, Any] = {
            "name": current.name if current != repo_path else repo_path.name,
            "path": rel,
            "type": "directory" if current.is_dir() else "file",
        }
        if current.is_dir() and depth < max_depth:
            children = []
            for entry in sorted(current.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                if entry.name in IGNORE_DIRS:
                    continue
                children.append(walk_node(entry, depth + 1))
            node["children"] = children
        elif current.is_file():
            node["size"] = current.stat().st_size
        return node

    return walk_node(repo_path, 0)


def _path_to_module(rel_path: str) -> str:
    p = rel_path
    if p.startswith("src/"):
        p = p[4:]
    p = p.rsplit(".", 1)[0]
    parts = [part for part in p.split("/") if part and part != "__init__"]
    return ".".join(parts) or rel_path


class RepoDNAAnalyzer:
    """Produces a repository-grounded intelligence report and dependency graph."""

    def __init__(self, store: StateStore):
        self.store = store

    def analyze(self) -> RepoDNAReport:
        repo_rec = self.store.state.repository
        if not repo_rec:
            raise RuntimeError("No repository loaded. Load a repository first.")

        t0 = time.perf_counter()
        self.store.set_stage_status("repodna", StageStatus.RUNNING, "Analyzing AST, dependencies, and tests")
        self.store.emit_event("REPODNA", f"Scanning repository tree and AST for '{repo_rec.repository_name}'...")

        repo_path = Path(repo_rec.local_path)
        source_files: List[str] = []
        test_files: List[str] = []
        doc_files: List[str] = []
        config_files: List[str] = []

        for root, dirs, files in os.walk(repo_path):
            dirs[:] = sorted([d for d in dirs if d not in IGNORE_DIRS])
            for fname in sorted(files):
                full = Path(root) / fname
                rel = full.relative_to(repo_path).as_posix()
                ext = full.suffix.lower()
                is_test = (
                    "/tests/" in f"/{rel}/"
                    or "/test/" in f"/{rel}/"
                    or fname.startswith("test_")
                    or fname.endswith("_test.py")
                    or ".test." in fname
                    or ".spec." in fname
                )
                if fname in CONFIG_NAMES or ext in {".toml", ".yaml", ".yml", ".ini"}:
                    config_files.append(rel)
                if ext in DOC_EXTS:
                    doc_files.append(rel)
                if ext in SOURCE_EXTS:
                    if is_test:
                        test_files.append(rel)
                    else:
                        source_files.append(rel)

        all_classes: List[CodeSymbol] = []
        all_functions: List[CodeSymbol] = []
        raw_edges: List[DependencyEdge] = []
        internal_modules: List[str] = []
        module_entries: List[Dict[str, Any]] = []

        for rel in source_files:
            mod_name = _path_to_module(rel)
            if mod_name not in internal_modules:
                internal_modules.append(mod_name)
            fpath = repo_path / rel
            if rel.endswith(".py"):
                cls, fns, edges = parse_python_file(fpath, rel, mod_name)
            else:
                cls, fns, edges = parse_generic_source_file(fpath, rel, mod_name, repo_rec.language)

            all_classes.extend(cls)
            all_functions.extend(fns)
            raw_edges.extend(edges)
            module_entries.append(
                {
                    "module": mod_name,
                    "file_path": rel,
                    "classes": len(cls),
                    "functions": len(fns),
                    "loc": len(fpath.read_text(encoding="utf-8", errors="ignore").splitlines()),
                }
            )

        _, resolved_edges, graph_metrics = build_dependency_graph(internal_modules, raw_edges)
        for m in module_entries:
            gm = graph_metrics.get(m["module"], {"in_degree": 0, "out_degree": 0})
            m["in_degree"] = gm["in_degree"]
            m["out_degree"] = gm["out_degree"]

        public_apis = [s for s in (all_classes + all_functions) if s.is_public]
        test_mappings = extract_test_mappings(repo_path, test_files, internal_modules)
        existing_features = build_behavior_inventory(public_apis, test_mappings)
        extension_points = identify_extension_points(all_classes, all_functions, test_mappings)

        summary = (
            f"Analyzed {len(source_files)} source files across {len(internal_modules)} modules, "
            f"{len(test_files)} test files, {len(all_classes)} classes, and {len(all_functions)} functions/methods. "
            f"Identified {len(extension_points)} grounded extension points and {len(resolved_edges)} dependency edges."
        )

        report = RepoDNAReport(
            repository=repo_rec.repository_name,
            language=repo_rec.language,
            test_framework=repo_rec.test_framework,
            base_commit=repo_rec.base_commit,
            directory_tree=_build_directory_tree(repo_path),
            source_files=source_files,
            test_files=test_files,
            doc_files=doc_files,
            config_files=config_files,
            modules=module_entries,
            classes=all_classes,
            functions=all_functions,
            public_apis=public_apis,
            dependencies=resolved_edges,
            existing_features=existing_features,
            existing_tests=test_mappings,
            extension_points=extension_points,
            architecture_summary=summary,
            analysis_notes=[
                "Static AST analysis accurately captures explicit imports and symbol definitions.",
                "Dynamic runtime monkey-patching, getattr dispatch, and plugin entrypoints are not fully visible statically.",
            ],
        )

        self.store.state.repodna = report
        out_path = self.store.analysis_dir / "repodna_report.json"
        out_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")

        dur = round((time.perf_counter() - t0) * 1000.0, 2)
        self.store.set_stage_status("repodna", StageStatus.PASSED, f"{len(internal_modules)} modules, {len(extension_points)} EPs")
        self.store.emit_event(
            "REPODNA",
            summary,
            level="success",
            duration_ms=dur,
        )
        return report
