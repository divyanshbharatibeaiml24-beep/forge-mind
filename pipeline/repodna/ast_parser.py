from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Dict, List, Tuple

from ..models import CodeSymbol, DependencyEdge


def _format_arg(arg: ast.arg) -> str:
    name = arg.arg
    if arg.annotation is not None:
        try:
            return f"{name}: {ast.unparse(arg.annotation)}"
        except Exception:
            return name
    return name


def _format_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = []
    posonly = getattr(node.args, "posonlyargs", [])
    normal = node.args.args
    all_pos = list(posonly) + list(normal)
    defaults = [None] * (len(all_pos) - len(node.args.defaults)) + list(node.args.defaults)
    for idx, (a, d) in enumerate(zip(all_pos, defaults)):
        s = _format_arg(a)
        if d is not None:
            try:
                s += f" = {ast.unparse(d)}"
            except Exception:
                s += " = ..."
        args.append(s)
        if posonly and idx == len(posonly) - 1:
            args.append("/")
    if node.args.vararg:
        args.append("*" + _format_arg(node.args.vararg))
    elif node.args.kwonlyargs:
        args.append("*")
    for a, d in zip(node.args.kwonlyargs, node.args.kw_defaults):
        s = _format_arg(a)
        if d is not None:
            try:
                s += f" = {ast.unparse(d)}"
            except Exception:
                s += " = ..."
        args.append(s)
    if node.args.kwarg:
        args.append("**" + _format_arg(node.args.kwarg))
    ret = ""
    if node.returns is not None:
        try:
            ret = f" -> {ast.unparse(node.returns)}"
        except Exception:
            pass
    prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
    return f"{prefix}{node.name}({', '.join(args)}){ret}"


def parse_python_file(
    file_path: Path, rel_path: str, module_name: str
) -> Tuple[List[CodeSymbol], List[CodeSymbol], List[DependencyEdge]]:
    """Extract classes, functions/methods, and import edges using Python AST."""
    classes: List[CodeSymbol] = []
    functions: List[CodeSymbol] = []
    edges: List[DependencyEdge] = []

    try:
        source = file_path.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError:
        return classes, functions, edges

    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                edges.append(
                    DependencyEdge(
                        source=module_name,
                        target=alias.name,
                        relation="imports",
                        evidence_file=rel_path,
                        evidence_line=node.lineno,
                        confidence=1.0,
                        inferred=False,
                    )
                )
        elif isinstance(node, ast.ImportFrom):
            target = node.module or ""
            if node.level and node.level > 0:
                parts = module_name.split(".")
                prefix_parts = parts[: max(0, len(parts) - node.level)]
                if target:
                    target = ".".join(prefix_parts + [target]) if prefix_parts else target
                else:
                    target = ".".join(prefix_parts) or module_name
            if target:
                edges.append(
                    DependencyEdge(
                        source=module_name,
                        target=target,
                        relation="from_imports",
                        evidence_file=rel_path,
                        evidence_line=node.lineno,
                        confidence=1.0,
                        inferred=False,
                    )
                )
        elif isinstance(node, ast.ClassDef):
            decs = []
            for d in node.decorator_list:
                try:
                    decs.append(ast.unparse(d))
                except Exception:
                    pass
            bases = []
            for b in node.bases:
                try:
                    bases.append(ast.unparse(b))
                except Exception:
                    pass
            sig = f"class {node.name}({', '.join(bases)})" if bases else f"class {node.name}"
            doc = ast.get_docstring(node) or ""
            classes.append(
                CodeSymbol(
                    name=node.name,
                    kind="class",
                    module=module_name,
                    file_path=rel_path,
                    line_start=node.lineno,
                    line_end=getattr(node, "end_lineno", node.lineno) or node.lineno,
                    signature=sig,
                    decorators=decs,
                    docstring=doc[:400],
                    is_public=not node.name.startswith("_"),
                )
            )
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    m_decs = []
                    for d in item.decorator_list:
                        try:
                            m_decs.append(ast.unparse(d))
                        except Exception:
                            pass
                    functions.append(
                        CodeSymbol(
                            name=f"{node.name}.{item.name}",
                            kind="method",
                            module=module_name,
                            file_path=rel_path,
                            line_start=item.lineno,
                            line_end=getattr(item, "end_lineno", item.lineno) or item.lineno,
                            signature=_format_signature(item),
                            decorators=m_decs,
                            docstring=(ast.get_docstring(item) or "")[:400],
                            is_public=not item.name.startswith("_") or item.name in ("__call__", "__init__"),
                        )
                    )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            decs = []
            for d in node.decorator_list:
                try:
                    decs.append(ast.unparse(d))
                except Exception:
                    pass
            functions.append(
                CodeSymbol(
                    name=node.name,
                    kind="function",
                    module=module_name,
                    file_path=rel_path,
                    line_start=node.lineno,
                    line_end=getattr(node, "end_lineno", node.lineno) or node.lineno,
                    signature=_format_signature(node),
                    decorators=decs,
                    docstring=(ast.get_docstring(node) or "")[:400],
                    is_public=not node.name.startswith("_"),
                )
            )

    return classes, functions, edges


def parse_generic_source_file(
    file_path: Path, rel_path: str, module_name: str, language: str
) -> Tuple[List[CodeSymbol], List[CodeSymbol], List[DependencyEdge]]:
    """Heuristic syntax extraction for TypeScript/JavaScript and C++ files."""
    classes: List[CodeSymbol] = []
    functions: List[CodeSymbol] = []
    edges: List[DependencyEdge] = []

    text = file_path.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()

    if language in ("typescript", "javascript"):
        for idx, line in enumerate(lines, start=1):
            m_imp = re.match(r"""^\s*import\s+.*?\s+from\s+['"]([^'"]+)['"]""", line)
            if m_imp:
                edges.append(
                    DependencyEdge(
                        source=module_name,
                        target=m_imp.group(1),
                        relation="imports",
                        evidence_file=rel_path,
                        evidence_line=idx,
                        confidence=0.95,
                        inferred=False,
                    )
                )
            m_cls = re.match(r"^\s*(export\s+)?(class|interface|type)\s+([A-Za-z0-9_]+)", line)
            if m_cls:
                classes.append(
                    CodeSymbol(
                        name=m_cls.group(3),
                        kind=m_cls.group(2),
                        module=module_name,
                        file_path=rel_path,
                        line_start=idx,
                        line_end=idx,
                        signature=line.strip()[:160],
                        is_public=bool(m_cls.group(1)),
                    )
                )
            m_fn = re.match(r"^\s*(export\s+)?(async\s+)?function\s+([A-Za-z0-9_]+)\s*\(([^)]*)\)", line)
            if m_fn:
                functions.append(
                    CodeSymbol(
                        name=m_fn.group(3),
                        kind="function",
                        module=module_name,
                        file_path=rel_path,
                        line_start=idx,
                        line_end=idx,
                        signature=line.strip()[:160],
                        is_public=bool(m_fn.group(1)),
                    )
                )
    elif language == "cpp":
        for idx, line in enumerate(lines, start=1):
            m_inc = re.match(r'^\s*#include\s+[<"]([^>"]+)[>"]', line)
            if m_inc:
                edges.append(
                    DependencyEdge(
                        source=module_name,
                        target=m_inc.group(1),
                        relation="includes",
                        evidence_file=rel_path,
                        evidence_line=idx,
                        confidence=0.95,
                        inferred=False,
                    )
                )
            m_cls = re.match(r"^\s*(class|struct)\s+([A-Za-z0-9_]+)", line)
            if m_cls:
                classes.append(
                    CodeSymbol(
                        name=m_cls.group(2),
                        kind=m_cls.group(1),
                        module=module_name,
                        file_path=rel_path,
                        line_start=idx,
                        line_end=idx,
                        signature=line.strip()[:160],
                        is_public=True,
                    )
                )

    return classes, functions, edges
