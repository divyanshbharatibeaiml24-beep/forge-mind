from __future__ import annotations

import ast
import copy
import re
import time
from pathlib import Path
from typing import List, Tuple

from ..commit_validator import run_native_tests
from ..models import MutantResult


class _MutationCandidate:
    def __init__(self, file_path: str, line: int, mut_type: str, orig: str, mut_src: str, mut_line: str):
        self.file_path = file_path
        self.line = line
        self.mut_type = mut_type
        self.orig = orig
        self.mut_src = mut_src
        self.mut_line = mut_line


def _generate_python_mutants(file_path: Path, rel_path: str, max_mutants: int = 8) -> List[_MutationCandidate]:
    source = file_path.read_text(encoding="utf-8", errors="ignore")
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError:
        return []

    lines = source.splitlines()
    candidates: List[_MutationCandidate] = []

    class Mutator(ast.NodeTransformer):
        pass

    # Collect target AST nodes for targeted behavioral mutations
    targets: List[Tuple[int, str, ast.AST]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and node.ops:
            op = node.ops[0]
            if isinstance(op, (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Is, ast.IsNot, ast.In, ast.NotIn)):
                targets.append((node.lineno, "comparison_flip", node))
        elif isinstance(node, ast.If):
            targets.append((node.lineno, "negate_branch_guard", node))
        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            targets.append((node.lineno, "boolean_flip", node))

    # Deduplicate by line and pick diverse mutation types
    seen_lines = set()
    for lineno, mut_type, _ in targets:
        if lineno in seen_lines or lineno < 1 or lineno > len(lines):
            continue
        seen_lines.add(lineno)

        cloned = copy.deepcopy(tree)
        applied_info = {"done": False, "orig": lines[lineno - 1].strip(), "mut": ""}

        class SingleNodeMutator(ast.NodeTransformer):
            def visit_Compare(self, n: ast.Compare):
                if not applied_info["done"] and n.lineno == lineno and mut_type == "comparison_flip" and n.ops:
                    op = n.ops[0]
                    swap = {
                        ast.Eq: ast.NotEq(),
                        ast.NotEq: ast.Eq(),
                        ast.Lt: ast.GtE(),
                        ast.LtE: ast.Gt(),
                        ast.Gt: ast.LtE(),
                        ast.GtE: ast.Lt(),
                        ast.Is: ast.IsNot(),
                        ast.IsNot: ast.Is(),
                        ast.In: ast.NotIn(),
                        ast.NotIn: ast.In(),
                    }.get(type(op))
                    if swap is not None:
                        n.ops[0] = swap
                        applied_info["done"] = True
                        try:
                            applied_info["mut"] = ast.unparse(n)
                        except Exception:
                            applied_info["mut"] = "<mutated comparison>"
                return self.generic_visit(n)

            def visit_If(self, n: ast.If):
                if not applied_info["done"] and n.lineno == lineno and mut_type == "negate_branch_guard":
                    n.test = ast.UnaryOp(op=ast.Not(), operand=n.test)
                    applied_info["done"] = True
                    try:
                        applied_info["mut"] = f"if {ast.unparse(n.test)}:"
                    except Exception:
                        applied_info["mut"] = "if not (...):"
                return self.generic_visit(n)

            def visit_Constant(self, n: ast.Constant):
                if not applied_info["done"] and n.lineno == lineno and mut_type == "boolean_flip" and isinstance(n.value, bool):
                    n.value = not n.value
                    applied_info["done"] = True
                    applied_info["mut"] = str(n.value)
                return n

        mutated_tree = SingleNodeMutator().visit(cloned)
        if not applied_info["done"]:
            continue
        ast.fix_missing_locations(mutated_tree)
        try:
            mut_src = ast.unparse(mutated_tree) + "\n"
        except Exception:
            continue

        candidates.append(
            _MutationCandidate(
                file_path=rel_path,
                line=lineno,
                mut_type=mut_type,
                orig=applied_info["orig"][:140],
                mut_src=mut_src,
                mut_line=applied_info["mut"][:140],
            )
        )
        if len(candidates) >= max_mutants:
            break

    return candidates


def _extract_failed_tests(pytest_output: str) -> List[str]:
    failed: List[str] = []
    for line in pytest_output.splitlines():
        m = re.match(r"^FAILED\s+([^\s]+)", line.strip())
        if m:
            failed.append(m.group(1))
    return failed


def run_mutation_testing(
    worktree_dir: Path,
    changed_files: List[str],
    feature_test_rel: str,
    language: str,
    test_framework: str,
    max_mutants: int = 6,
) -> Tuple[List[MutantResult], float, int, int]:
    """Execute real AST mutation testing against feature tests inside the task worktree."""
    if language != "python":
        return [], 0.0, 0, 0

    all_candidates: List[_MutationCandidate] = []
    py_changed = [f for f in changed_files if f.endswith(".py") and not Path(f).name.startswith("test_")]
    for rel in py_changed:
        fpath = worktree_dir / rel
        if fpath.exists():
            remaining = max_mutants - len(all_candidates)
            if remaining <= 0:
                break
            all_candidates.extend(_generate_python_mutants(fpath, rel, max_mutants=remaining))

    results: List[MutantResult] = []
    killed = 0
    non_eq = 0

    for idx, cand in enumerate(all_candidates, start=1):
        fpath = worktree_dir / cand.file_path
        original_text = fpath.read_text(encoding="utf-8")
        t0 = time.perf_counter()
        try:
            fpath.write_text(cand.mut_src, encoding="utf-8")
            run = run_native_tests(
                worktree_dir,
                language=language,
                test_framework=test_framework,
                test_targets=[feature_test_rel],
                timeout_seconds=45,
            )
            dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            detecting = _extract_failed_tests(run.stdout + "\n" + run.stderr)
            if run.exit_code != 0 and (run.failed_count > 0 or detecting):
                status = "killed"
                killed += 1
                non_eq += 1
            else:
                status = "survived"
                non_eq += 1
            results.append(
                MutantResult(
                    mutant_id=f"M{idx:03d}",
                    file_path=cand.file_path,
                    line_number=cand.line,
                    mutation_type=cand.mut_type,
                    original_code=cand.orig,
                    mutated_code=cand.mut_line,
                    status=status,
                    detecting_tests=detecting,
                    duration_ms=dur_ms,
                )
            )
        except Exception as exc:
            dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            results.append(
                MutantResult(
                    mutant_id=f"M{idx:03d}",
                    file_path=cand.file_path,
                    line_number=cand.line,
                    mutation_type=cand.mut_type,
                    original_code=cand.orig,
                    mutated_code=cand.mut_line,
                    status="error",
                    detecting_tests=[],
                    duration_ms=dur_ms,
                )
            )
        finally:
            fpath.write_text(original_text, encoding="utf-8")

    score = round((killed / non_eq) * 100.0, 2) if non_eq > 0 else 0.0
    return results, score, killed, non_eq
