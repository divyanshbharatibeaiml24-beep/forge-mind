from __future__ import annotations

from typing import Dict, List, Tuple

import networkx as nx

from ..models import DependencyEdge


def build_dependency_graph(
    internal_modules: List[str], edges: List[DependencyEdge]
) -> Tuple[nx.DiGraph, List[DependencyEdge], Dict[str, Dict[str, int]]]:
    """Construct a NetworkX directed dependency graph focusing on internal + key external edges."""
    g = nx.DiGraph()
    for mod in internal_modules:
        g.add_node(mod, kind="internal")

    resolved_edges: List[DependencyEdge] = []
    internal_set = set(internal_modules)

    for edge in edges:
        target = edge.target
        # Match shortest internal module suffix/prefix
        matched_internal = None
        if target in internal_set:
            matched_internal = target
        else:
            for mod in internal_modules:
                if mod.endswith("." + target) or target.startswith(mod + "."):
                    matched_internal = mod
                    break

        node_target = matched_internal or target
        if not g.has_node(node_target):
            g.add_node(node_target, kind="external" if matched_internal is None else "internal")

        if edge.source != node_target:
            g.add_edge(
                edge.source,
                node_target,
                relation=edge.relation,
                evidence_file=edge.evidence_file,
                evidence_line=edge.evidence_line,
                confidence=edge.confidence,
            )
            resolved_edges.append(
                DependencyEdge(
                    source=edge.source,
                    target=node_target,
                    relation=edge.relation,
                    evidence_file=edge.evidence_file,
                    evidence_line=edge.evidence_line,
                    confidence=edge.confidence,
                    inferred=edge.inferred,
                )
            )

    metrics: Dict[str, Dict[str, int]] = {}
    for mod in internal_modules:
        metrics[mod] = {
            "in_degree": g.in_degree(mod) if g.has_node(mod) else 0,
            "out_degree": g.out_degree(mod) if g.has_node(mod) else 0,
        }

    return g, resolved_edges, metrics
