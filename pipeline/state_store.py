from __future__ import annotations

import asyncio
import hashlib
import json
import threading
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .models import (
    LiveEvent,
    PipelineState,
    StageStatus,
    StageTiming,
    utc_now_iso,
)


class StateStore:
    """Thread-safe persistent state store and real-time event bus for FORGE-MIND."""

    def __init__(self, root_dir: Path):
        self.root_dir = root_dir
        self.analysis_dir = root_dir / "analysis"
        self.workspaces_dir = root_dir / "workspaces"
        self.generated_tasks_dir = root_dir / "generated_tasks"
        self.reports_dir = root_dir / "reports"
        self.logs_dir = root_dir / "logs"

        for d in [
            self.analysis_dir,
            self.workspaces_dir,
            self.generated_tasks_dir,
            self.reports_dir,
            self.logs_dir,
        ]:
            d.mkdir(parents=True, exist_ok=True)

        self.state_file = self.analysis_dir / "pipeline_state.json"
        self._lock = threading.RLock()
        self._subscribers: List[asyncio.Queue] = []
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self.state = self._load_or_init()

    def set_event_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def _load_or_init(self) -> PipelineState:
        if self.state_file.exists():
            try:
                raw = json.loads(self.state_file.read_text(encoding="utf-8"))
                return PipelineState.model_validate(raw)
            except Exception:
                pass
        return PipelineState(run_id=f"run_{uuid.uuid4().hex[:8]}")

    def save(self) -> None:
        with self._lock:
            self.state.updated_at = utc_now_iso()
            self.state_file.write_text(
                self.state.model_dump_json(indent=2),
                encoding="utf-8",
            )

    def reset(self) -> PipelineState:
        with self._lock:
            self.state = PipelineState(run_id=f"run_{uuid.uuid4().hex[:8]}")
            self.save()
            self.emit_event("SYSTEM", "Pipeline state reset. Ready for new repository.", level="warning")
            return self.state

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def emit_event(
        self,
        stage: str,
        message: str,
        level: str = "info",
        task_id: Optional[str] = None,
        duration_ms: Optional[float] = None,
    ) -> LiveEvent:
        evt = LiveEvent(
            id=uuid.uuid4().hex[:10],
            stage=stage,
            task_id=task_id,
            level=level,
            message=message,
            duration_ms=duration_ms,
        )
        with self._lock:
            self.state.events.append(evt)
            if len(self.state.events) > 500:
                self.state.events = self.state.events[-500:]
            log_file = self.logs_dir / "pipeline_events.jsonl"
            with log_file.open("a", encoding="utf-8") as fh:
                fh.write(evt.model_dump_json() + "\n")
            self.save()
            subs = list(self._subscribers)

        if self._loop and subs:
            payload = evt.model_dump()
            for q in subs:
                try:
                    self._loop.call_soon_threadsafe(q.put_nowait, payload)
                except Exception:
                    pass
        return evt

    def set_stage_status(self, stage: str, status: StageStatus, detail: str = "") -> None:
        with self._lock:
            self.state.stage_statuses[stage] = status
            now = utc_now_iso()
            if status == StageStatus.RUNNING:
                self.state.stage_timings.append(
                    StageTiming(stage=stage, started_at=now, status=status, detail=detail)
                )
            else:
                for timing in reversed(self.state.stage_timings):
                    if timing.stage == stage and timing.finished_at is None:
                        timing.finished_at = now
                        timing.status = status
                        if detail:
                            timing.detail = detail
                        try:
                            from datetime import datetime
                            t0 = datetime.fromisoformat(timing.started_at)
                            t1 = datetime.fromisoformat(now)
                            timing.duration_ms = round((t1 - t0).total_seconds() * 1000.0, 2)
                        except Exception:
                            pass
                        break
            self.save()

    @staticmethod
    def sha256_file(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

    @staticmethod
    def sha256_text(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()
