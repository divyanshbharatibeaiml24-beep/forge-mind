from __future__ import annotations

from typing import List, Tuple

from ..models import RepoDNAReport


def select_regression_tests(
    changed_files: List[str],
    repodna: RepoDNAReport,
) -> Tuple[List[str], List[str]]:
    """Select existing regression test files and test names using dependency & file mappings."""
    changed_mods = set()
    for cf in changed_files:
        norm = cf.replace("\\", "/")
        if norm.startswith("src/"):
            norm = norm[4:]
        mod = norm.rsplit(".", 1)[0].replace("/", ".")
        if mod.endswith(".__init__"):
            mod = mod[: -len(".__init__")]
        changed_mods.add(mod)

    # Expand via RepoDNA reverse dependency edges
    dependent_mods = set(changed_mods)
    for edge in repodna.dependencies:
        if any(edge.target == cm or edge.target.startswith(cm + ".") for cm in changed_mods):
            dependent_mods.add(edge.source)

    selected_files: List[str] = []
    selected_names: List[str] = []

    for tm in repodna.existing_tests:
        if any(cm in dependent_mods or cm.split(".")[0] in {d.split(".")[0] for d in dependent_mods} for cm in tm.covered_modules):
            selected_files.append(tm.test_file)
            selected_names.extend(f"{tm.test_file}::{tn}" for tn in tm.test_names)

    # Always include full baseline test files if dependency matching is narrow so regression suite is comprehensive
    if not selected_files:
        for tm in repodna.existing_tests:
            selected_files.append(tm.test_file)
            selected_names.extend(f"{tm.test_file}::{tn}" for tn in tm.test_names)

    return sorted(set(selected_files)), selected_names
