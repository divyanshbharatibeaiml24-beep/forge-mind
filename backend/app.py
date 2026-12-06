from __future__ import annotations

import asyncio
import json
import os
import shutil
import threading
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from pipeline.behaviorspace.diversity_engine import DiversityEngine
from pipeline.llm_client import NvidiaClient
from pipeline.models import NoveltyStatus, StageStatus, SystemHealth
from pipeline.needfinder.feasibility_scorer import score_and_rank
from pipeline.needfinder.feature_discovery import FeatureDiscoveryEngine
from pipeline.needfinder.novelty_checker import NoveltyChecker
from pipeline.proofengine.reference_builder import ProofEngineBuilder
from pipeline.repodna.analyzer import RepoDNAAnalyzer
from pipeline.reporting.metrics import compute_kpis
from pipeline.reporting.report_generator import build_evidence_bundle, generate_pdf_report
from pipeline.repository_manager import RepositoryManager
from pipeline.sample_repo import create_sample_python_cli_repo
from pipeline.state_store import StateStore
from pipeline.trustgate.execution_validator import TrustGateValidator, check_docker_and_harbor


ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

store = StateStore(ROOT_DIR)
llm_client = NvidiaClient()
repo_manager = RepositoryManager(store)
repodna_analyzer = RepoDNAAnalyzer(store)
needfinder_engine = FeatureDiscoveryEngine(store, llm_client)
novelty_checker = NoveltyChecker(store)
diversity_engine = DiversityEngine(store)
proof_builder = ProofEngineBuilder(store, llm_client)
trustgate_validator = TrustGateValidator(store)

app = FastAPI(title="FORGE-MIND Command Center API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def _bind_loop() -> None:
    store.set_event_loop(asyncio.get_running_loop())


# ---------------- Request Schemas ----------------

class CloneRepoRequest(BaseModel):
    repository_url: str
    ref: Optional[str] = None


class CheckoutRequest(BaseModel):
    ref: str


class RunModeRequest(BaseModel):
    use_llm: bool = True
    run_mutations: bool = True


class RescoreRequest(BaseModel):
    weights: Dict[str, float]


class NoveltyOverrideRequest(BaseModel):
    candidate_id: str
    status: NoveltyStatus
    reason: str


class UpdateProofRequest(BaseModel):
    reference_patch: str
    feature_test_code: Optional[str] = None
    run_mutations: bool = True


class NvidiaSettingsRequest(BaseModel):
    api_key: Optional[str] = None
    model: Optional[str] = None
    base_url: Optional[str] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    timeout_seconds: Optional[float] = None


# ---------------- Health & State ----------------

@app.get("/api/health")
def get_health() -> Dict[str, Any]:
    docker_ok, docker_detail, harbor_ok, harbor_ver, harbor_detail = check_docker_and_harbor()
    repo = store.state.repository
    health = SystemHealth(
        repository_connected=repo is not None,
        repository_label=f"{repo.repository_name} ({repo.base_commit[:8]})" if repo else "No repository loaded",
        nvidia_api_configured=llm_client.config.is_configured,
        nvidia_api_verified=llm_client.config.verified,
        nvidia_model=llm_client.config.model,
        nvidia_latency_ms=llm_client.config.last_latency_ms,
        nvidia_last_tokens=llm_client.config.last_tokens,
        nvidia_status_detail=llm_client.config.last_status_detail,
        docker_available=docker_ok,
        docker_detail=docker_detail,
        harbor_available=harbor_ok,
        harbor_version=harbor_ver,
        harbor_detail=harbor_detail,
    )
    return health.model_dump()


@app.get("/api/state")
def get_state() -> Dict[str, Any]:
    return {
        "state": store.state.model_dump(),
        "kpis": compute_kpis(store.state),
    }


@app.get("/api/events/stream")
async def stream_events():
    q = store.subscribe()

    async def event_gen():
        try:
            # Send recent history snapshot
            for evt in store.state.events[-30:]:
                yield f"data: {json.dumps(evt.model_dump())}\n\n"
            while True:
                try:
                    item = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"data: {json.dumps(item)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            store.unsubscribe(q)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


# ---------------- Repository Manager ----------------

@app.post("/api/repo/clone")
def clone_repo(req: CloneRepoRequest) -> Dict[str, Any]:
    try:
        rec = repo_manager.load_from_github_or_path(req.repository_url, ref=req.ref)
        return {"repository": rec.model_dump(), "kpis": compute_kpis(store.state)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/repo/upload-zip")
async def upload_repo_zip(file: UploadFile = File(...)) -> Dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Please upload a valid .zip archive.")
    try:
        content = await file.read()
        rec = repo_manager.load_from_zip(content, file.filename)
        return {"repository": rec.model_dump(), "kpis": compute_kpis(store.state)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/repo/load-sample")
def load_sample_repo() -> Dict[str, Any]:
    try:
        sample_dir = ROOT_DIR / "workspaces" / "_sample_taskkit_seed"
        create_sample_python_cli_repo(sample_dir)
        rec = repo_manager.load_from_github_or_path(str(sample_dir))
        return {"repository": rec.model_dump(), "kpis": compute_kpis(store.state)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/repo/checkout")
def checkout_ref(req: CheckoutRequest) -> Dict[str, Any]:
    try:
        rec = repo_manager.switch_commit(req.ref)
        return {"repository": rec.model_dump(), "kpis": compute_kpis(store.state)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/repo/baseline")
def run_baseline() -> Dict[str, Any]:
    try:
        res = repo_manager.run_baseline()
        return {"baseline": res.model_dump(), "kpis": compute_kpis(store.state)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/repo/file")
def read_repo_file(path: str = Query(...)) -> Dict[str, Any]:
    repo = store.state.repository
    if not repo:
        raise HTTPException(status_code=404, detail="No repository loaded.")
    root = Path(repo.local_path).resolve()
    target = (root / path).resolve()
    if not str(target).startswith(str(root)) or not target.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {path}")
    text = target.read_text(encoding="utf-8", errors="ignore")
    return {"path": path, "content": text, "lines": len(text.splitlines())}


# ---------------- RepoDNA ----------------

@app.post("/api/repodna/run")
def run_repodna() -> Dict[str, Any]:
    try:
        report = repodna_analyzer.analyze()
        return {"repodna": report.model_dump(), "kpis": compute_kpis(store.state)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------- NeedFinder & Novelty ----------------

@app.post("/api/needfinder/run")
def run_needfinder(req: RunModeRequest) -> Dict[str, Any]:
    try:
        cands = needfinder_engine.discover(use_llm=req.use_llm)
        return {
            "candidates": [c.model_dump() for c in cands],
            "kpis": compute_kpis(store.state),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/needfinder/rescore")
def rescore_candidates(req: RescoreRequest) -> Dict[str, Any]:
    store.state.scoring_weights = req.weights
    score_and_rank(store.state.candidates, req.weights)
    store.save()
    return {
        "candidates": [c.model_dump() for c in store.state.candidates],
        "kpis": compute_kpis(store.state),
    }


@app.post("/api/novelty/run")
def run_novelty() -> Dict[str, Any]:
    try:
        cands = novelty_checker.validate_all()
        score_and_rank(cands, store.state.scoring_weights)
        store.save()
        return {"candidates": [c.model_dump() for c in cands], "kpis": compute_kpis(store.state)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/novelty/override")
def override_novelty(req: NoveltyOverrideRequest) -> Dict[str, Any]:
    cand = next((c for c in store.state.candidates if c.candidate_id == req.candidate_id), None)
    if not cand:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    cand.novelty_status = req.status
    if cand.novelty_evidence:
        cand.novelty_evidence.manual_override = req.status
        cand.novelty_evidence.override_reason = req.reason
    store.state.manual_corrections.append(
        {
            "target": req.candidate_id,
            "action": f"Novelty override -> {req.status.value}",
            "reason": req.reason,
        }
    )
    score_and_rank(store.state.candidates, store.state.scoring_weights)
    store.emit_event("NOVELTY_VALIDATOR", f"Manual override on {req.candidate_id} -> {req.status.value}: {req.reason}", level="warning")
    return {"candidates": [c.model_dump() for c in store.state.candidates], "kpis": compute_kpis(store.state)}


# ---------------- BehaviorSpace ----------------

@app.post("/api/behaviorspace/run")
def run_behaviorspace() -> Dict[str, Any]:
    try:
        rep = diversity_engine.select_five_tasks()
        return {
            "behaviorspace": rep.model_dump(),
            "tasks": [t.model_dump() for t in store.state.tasks],
            "kpis": compute_kpis(store.state),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------- ProofEngine ----------------

@app.post("/api/proofengine/run")
def run_proofengine_all(req: RunModeRequest) -> Dict[str, Any]:
    try:
        res = proof_builder.build_all(use_llm=req.use_llm, run_mutations=req.run_mutations)
        return {
            "results": [r.model_dump() for r in res],
            "kpis": compute_kpis(store.state),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/proofengine/run/{task_id}")
def run_proofengine_task(task_id: str, req: RunModeRequest) -> Dict[str, Any]:
    try:
        res = proof_builder.build_task(task_id, use_llm=req.use_llm, run_mutations=req.run_mutations)
        return {"proof": res.model_dump(), "kpis": compute_kpis(store.state)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/proofengine/update/{task_id}")
def update_proofengine_task(task_id: str, req: UpdateProofRequest) -> Dict[str, Any]:
    try:
        res = proof_builder.build_task(
            task_id,
            use_llm=False,
            run_mutations=req.run_mutations,
            custom_patch=req.reference_patch,
            custom_test_code=req.feature_test_code,
        )
        store.state.manual_corrections.append(
            {"target": task_id, "action": "Manual patch/test update", "reason": "Updated via ProofEngine editor"}
        )
        store.save()
        return {"proof": res.model_dump(), "kpis": compute_kpis(store.state)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------- TrustGate ----------------

@app.post("/api/trustgate/run")
def run_trustgate_all() -> Dict[str, Any]:
    try:
        res = trustgate_validator.validate_all()
        return {
            "results": [r.model_dump() for r in res],
            "release_gate": store.state.release_gate.model_dump(),
            "kpis": compute_kpis(store.state),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/trustgate/run/{task_id}")
def run_trustgate_task(task_id: str) -> Dict[str, Any]:
    try:
        res = trustgate_validator.validate_task(task_id)
        return {
            "trustgate": res.model_dump(),
            "release_gate": store.state.release_gate.model_dump(),
            "kpis": compute_kpis(store.state),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------- Full Orchestration ----------------

@app.post("/api/pipeline/run-all")
def run_full_pipeline(req: RunModeRequest) -> Dict[str, Any]:
    repo = store.state.repository
    if not repo:
        raise HTTPException(status_code=400, detail="Load a repository first before running the pipeline.")

    def _runner():
        try:
            if repo.baseline.status != StageStatus.PASSED:
                b = repo_manager.run_baseline()
                if b.status != StageStatus.PASSED:
                    store.emit_event("PIPELINE", "Pipeline halted: Baseline test suite did not pass.", level="error")
                    return
            repodna_analyzer.analyze()
            needfinder_engine.discover(use_llm=req.use_llm)
            diversity_engine.select_five_tasks()
            proof_builder.build_all(use_llm=req.use_llm, run_mutations=req.run_mutations)
            trustgate_validator.validate_all()
            build_evidence_bundle(
                store,
                model_name=llm_client.config.model if llm_client.config.is_configured and req.use_llm else "deterministic",
            )
            store.emit_event("PIPELINE", "End-to-end FORGE-MIND pipeline finished.", level="success")
        except Exception as exc:
            store.emit_event("PIPELINE", f"Pipeline error: {exc}", level="error")

    t = threading.Thread(target=_runner, daemon=True)
    t.start()
    return {"started": True, "message": "Pipeline execution started in background."}


# ---------------- Task Package Explorer ----------------

@app.get("/api/packages/{task_id}/files")
def list_package_files(task_id: str) -> Dict[str, Any]:
    pkg_dir = store.generated_tasks_dir / task_id
    if not pkg_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Package for {task_id} has not been built yet.")
    files = []
    for p in sorted(pkg_dir.rglob("*")):
        if p.is_file():
            files.append(
                {
                    "path": p.relative_to(pkg_dir).as_posix(),
                    "size": p.stat().st_size,
                }
            )
    return {"task_id": task_id, "files": files}


@app.get("/api/packages/{task_id}/file")
def read_package_file(task_id: str, path: str = Query(...)) -> Dict[str, Any]:
    pkg_dir = (store.generated_tasks_dir / task_id).resolve()
    target = (pkg_dir / path).resolve()
    if not str(target).startswith(str(pkg_dir)) or not target.is_file():
        raise HTTPException(status_code=404, detail="Package file not found.")
    return {"path": path, "content": target.read_text(encoding="utf-8", errors="ignore")}


@app.get("/api/packages/{task_id}/download")
def download_package_zip(task_id: str):
    pkg_dir = store.generated_tasks_dir / task_id
    if not pkg_dir.is_dir():
        raise HTTPException(status_code=404, detail="Package not found.")
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(pkg_dir.rglob("*")):
            if p.is_file():
                zf.write(p, f"{task_id}/{p.relative_to(pkg_dir).as_posix()}")
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={task_id}_harbor_package.zip"},
    )


@app.get("/api/packages/download-all")
def download_all_packages_zip():
    if not store.generated_tasks_dir.is_dir() or not any(store.generated_tasks_dir.iterdir()):
        raise HTTPException(status_code=404, detail="No generated packages found.")
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(store.generated_tasks_dir.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(store.generated_tasks_dir).as_posix())
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=forge_mind_5_harbor_packages.zip"},
    )


# ---------------- Evidence & Reports ----------------

@app.get("/api/reports/evidence")
def get_evidence_report() -> Dict[str, Any]:
    model = llm_client.config.model if llm_client.config.is_configured else "deterministic"
    return build_evidence_bundle(store, model_name=model)


@app.get("/api/reports/download/json")
def download_json_report():
    model = llm_client.config.model if llm_client.config.is_configured else "deterministic"
    build_evidence_bundle(store, model_name=model)
    path = store.reports_dir / "evidence_report.json"
    return FileResponse(path, media_type="application/json", filename="FORGE_MIND_evidence_report.json")


@app.get("/api/reports/download/pdf")
def download_pdf_report():
    model = llm_client.config.model if llm_client.config.is_configured else "deterministic"
    pdf_path = generate_pdf_report(store, model_name=model)
    return FileResponse(pdf_path, media_type="application/pdf", filename="FORGE_MIND_Evidence_Report.pdf")


# ---------------- Settings & NVIDIA Config ----------------

@app.get("/api/settings/nvidia")
def get_nvidia_settings() -> Dict[str, Any]:
    return {
        "api_key_masked": llm_client.config.masked_key(),
        "is_configured": llm_client.config.is_configured,
        "verified": llm_client.config.verified,
        "model": llm_client.config.model,
        "base_url": llm_client.config.base_url,
        "temperature": llm_client.config.temperature,
        "max_tokens": llm_client.config.max_tokens,
        "timeout_seconds": llm_client.config.timeout_seconds,
        "last_latency_ms": llm_client.config.last_latency_ms,
        "last_tokens": llm_client.config.last_tokens,
        "status_detail": llm_client.config.last_status_detail,
        "available_models": [
            "meta/llama-3.3-70b-instruct",
            "nvidia/llama-3.1-nemotron-70b-instruct",
            "qwen/qwen2.5-coder-32b-instruct",
            "deepseek-ai/deepseek-r1",
            "mistralai/codestral-22b-v0.1",
            "meta/llama-3.1-405b-instruct",
        ],
    }


@app.post("/api/settings/nvidia")
def update_nvidia_settings(req: NvidiaSettingsRequest) -> Dict[str, Any]:
    llm_client.update_config(
        api_key=req.api_key,
        model=req.model,
        base_url=req.base_url,
        temperature=req.temperature,
        max_tokens=req.max_tokens,
        timeout_seconds=req.timeout_seconds,
    )
    store.emit_event(
        "SETTINGS",
        f"NVIDIA model settings updated (model={llm_client.config.model}, configured={llm_client.config.is_configured}).",
        level="info",
    )
    return get_nvidia_settings()


@app.post("/api/settings/nvidia/test")
def test_nvidia_connection() -> Dict[str, Any]:
    res = llm_client.test_connection()
    store.emit_event(
        "SETTINGS",
        f"NVIDIA connection test: {res['detail']}",
        level="success" if res["ok"] else "warning",
        duration_ms=res.get("latency_ms"),
    )
    return {**res, "settings": get_nvidia_settings()}


@app.post("/api/settings/reset")
def reset_workspace() -> Dict[str, Any]:
    st = store.reset()
    return {"state": st.model_dump(), "kpis": compute_kpis(st)}


# ---------------- Serve Built Frontend (SPA) ----------------

FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        index_file = FRONTEND_DIST / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)
        raise HTTPException(status_code=404, detail="Frontend not built")
