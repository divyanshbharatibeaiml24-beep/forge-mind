from __future__ import annotations

import json
import platform
import sys
from pathlib import Path
from typing import Any, Dict

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..models import PipelineState, utc_now_iso
from ..state_store import StateStore
from .metrics import compute_kpis


def build_evidence_bundle(store: StateStore, model_name: str = "deterministic") -> Dict[str, Any]:
    st = store.state
    kpis = compute_kpis(st)

    artifact_hashes: Dict[str, str] = {}
    for fpath in sorted(store.analysis_dir.rglob("*.json")):
        artifact_hashes[fpath.relative_to(store.root_dir).as_posix()] = StateStore.sha256_file(fpath)
    for t in st.tasks:
        if t.trustgate:
            for k, h in t.trustgate.artifact_hashes.items():
                artifact_hashes[f"generated_tasks/{t.task_id}/{k}"] = h

    bundle = {
        "generated_at": utc_now_iso(),
        "forge_mind_version": "1.0.0",
        "environment": {
            "python_version": sys.version.split()[0],
            "platform": platform.platform(),
            "active_model": model_name,
        },
        "kpis": kpis,
        "provenance": {
            "repository_name": st.repository.repository_name if st.repository else None,
            "repository_url": st.repository.repository_url if st.repository else None,
            "source_type": st.repository.source_type if st.repository else None,
            "base_commit": st.repository.base_commit if st.repository else None,
            "commit_provenance_verified": st.repository.commit_provenance_verified if st.repository else False,
            "provenance_warning": st.repository.provenance_warning if st.repository else None,
            "working_tree_clean": st.repository.working_tree_clean if st.repository else False,
        },
        "baseline_results": st.repository.baseline.model_dump() if st.repository else None,
        "novelty_summary": [
            {
                "candidate_id": c.candidate_id,
                "name": c.name,
                "status": c.novelty_status.value,
                "max_similarity": c.novelty_evidence.max_similarity if c.novelty_evidence else None,
                "rationale": c.novelty_evidence.rationale if c.novelty_evidence else "",
            }
            for c in st.candidates
        ],
        "diversity_analysis": st.behaviorspace.model_dump() if st.behaviorspace else None,
        "tasks": [
            {
                "task_id": t.task_id,
                "title": t.title,
                "category": t.fingerprint.category.value,
                "base_commit": t.base_commit,
                "fingerprint": t.fingerprint.model_dump(),
                "proof": {
                    "patch_applies_cleanly": t.proof.patch_applies_cleanly,
                    "changed_files": t.proof.changed_files,
                    "feature_tests": f"{t.proof.feature_test_run.passed}/{t.proof.feature_test_run.total}",
                    "regression_tests": f"{t.proof.regression_test_run.passed}/{t.proof.regression_test_run.total}",
                    "mutation_score": t.proof.mutation_score,
                    "killed_mutants": t.proof.killed_mutants,
                    "non_equivalent_mutants": t.proof.non_equivalent_mutants,
                    "generation_source": t.proof.generation_source,
                    "duration_seconds": t.proof.duration_seconds,
                }
                if t.proof
                else None,
                "trustgate": {
                    "package_complete": t.trustgate.package_complete,
                    "nop_reward": t.trustgate.nop.actual_reward,
                    "nop_matched": t.trustgate.nop.reward_matched,
                    "oracle_reward": t.trustgate.oracle.actual_reward,
                    "oracle_matched": t.trustgate.oracle.reward_matched,
                    "harbor_cli_executed": t.trustgate.harbor_cli_executed,
                    "harbor_note": t.trustgate.harbor_note,
                    "overall_passed": t.trustgate.overall_passed,
                }
                if t.trustgate
                else None,
            }
            for t in st.tasks
        ],
        "release_gate": st.release_gate.model_dump(),
        "manual_corrections": st.manual_corrections,
        "artifact_hashes": artifact_hashes,
        "stage_timings": [s.model_dump() for s in st.stage_timings],
    }

    out_json = store.reports_dir / "evidence_report.json"
    out_json.write_text(json.dumps(bundle, indent=2), encoding="utf-8")
    return bundle


def generate_pdf_report(store: StateStore, model_name: str = "deterministic") -> Path:
    bundle = build_evidence_bundle(store, model_name=model_name)
    pdf_path = store.reports_dir / "FORGE_MIND_Evidence_Report.pdf"

    doc = SimpleDocTemplate(str(pdf_path), pagesize=letter, leftMargin=40, rightMargin=40, topMargin=40, bottomMargin=40)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("FMTitle", parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#0B2545"))
    h2_style = ParagraphStyle("FMH2", parent=styles["Heading2"], fontSize=13, textColor=colors.HexColor("#0E4D92"), spaceBefore=12)
    body_style = styles["BodyText"]

    story = [
        Paragraph("FORGE-MIND Evidence & Validation Report", title_style),
        Paragraph("Discover the feature. Engineer the challenge. Prove the solution.", styles["Italic"]),
        Spacer(1, 10),
        Paragraph(f"Generated: {bundle['generated_at']}", body_style),
        Paragraph(f"Python: {bundle['environment']['python_version']} | Active Model: {model_name}", body_style),
        Spacer(1, 12),
    ]

    prov = bundle["provenance"]
    story.append(Paragraph("1. Repository Provenance & Baseline Gate", h2_style))
    prov_rows = [
        ["Repository", str(prov.get("repository_name") or "N/A")],
        ["Source Type", str(prov.get("source_type") or "N/A")],
        ["Base Commit (40-char)", str(prov.get("base_commit") or "N/A")],
        ["Provenance Verified", str(prov.get("commit_provenance_verified"))],
        ["Working Tree Clean", str(prov.get("working_tree_clean"))],
    ]
    if bundle["baseline_results"]:
        b = bundle["baseline_results"]
        prov_rows.append(["Baseline Tests", f"{b['status']} ({b['passed_count']}/{b['total_count']} passed, {b['duration_seconds']}s)"])
    t_prov = Table(prov_rows, colWidths=[160, 360])
    t_prov.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF3F8")),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
    ]))
    story.append(t_prov)
    if prov.get("provenance_warning"):
        story.append(Spacer(1, 6))
        story.append(Paragraph(f"<b>Provenance Warning:</b> {prov['provenance_warning']}", body_style))

    story.append(Paragraph("2. Five-Task Generation & TrustGate Summary", h2_style))
    task_rows = [["Task ID", "Category", "Feature Tests", "Regression", "Mutation", "NOP", "ORACLE"]]
    for t in bundle["tasks"]:
        pr = t.get("proof") or {}
        tg = t.get("trustgate") or {}
        task_rows.append([
            t["task_id"],
            t["category"],
            pr.get("feature_tests", "-"),
            pr.get("regression_tests", "-"),
            f"{pr['mutation_score']}%" if pr.get("mutation_score") is not None else "-",
            str(tg.get("nop_reward", "-")),
            str(tg.get("oracle_reward", "-")),
        ])
    t_tasks = Table(task_rows, colWidths=[65, 115, 75, 75, 65, 55, 65])
    t_tasks.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B2545")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
    ]))
    story.append(t_tasks)

    story.append(Paragraph("3. Release Gate Verification", h2_style))
    rg = bundle["release_gate"]
    story.append(Paragraph(f"<b>Final Release Gate Ready:</b> {rg['ready_for_release']}", body_style))
    for g in rg.get("gates", []):
        mark = "[PASS]" if g["passed"] else "[FAIL]"
        story.append(Paragraph(f"{mark} <b>{g['name']}</b> — {g['detail']}", body_style))

    story.append(Paragraph("4. Artifact SHA-256 Hashes (Sample)", h2_style))
    for path_key, digest in list(bundle["artifact_hashes"].items())[:25]:
        story.append(Paragraph(f"<font name='Courier' size='7.5'>{digest[:24]}...  {path_key}</font>", body_style))

    doc.build(story)
    return pdf_path
