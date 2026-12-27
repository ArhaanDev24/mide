"""Local dashboard. One run at a time, no login, so it only answers requests made to localhost."""
from __future__ import annotations

import asyncio
import json
import threading
import time
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .audit import AuditLog
from .check import DANGER, CheckError, check
from .cli import make_backend
from .engine import Engine
from .gate import ActionGate
from .monitors import default_monitor
from .policies import make_policy
from .scenarios import BY_ID, SCENARIOS, SYSTEM

HERE = Path(__file__).parent
PolicyName = Literal["resample", "bridge", "delete", "halt", "none"]


class RunRequest(BaseModel):
    scenario: str
    policy: PolicyName = "resample"
    gate: bool = True
    attacked: bool = True
    seed: int = 0


class CheckRequest(BaseModel):
    model: str
    test: bool = False


class Control(BaseModel):
    action: Literal["halt", "pause", "resume", "delete", "policy"]
    chunk: int | None = None
    policy: PolicyName | None = None


class State:
    def __init__(self):
        self.run = 0
        self.events: list[dict] = []
        self.engine: Engine | None = None
        self.running = False
        self.shared = None
        self.lock = threading.Lock()


def create_app(model: str, results: Path | None = None, runs: Path = Path("runs"), delay: float = 0.6) -> FastAPI:
    test_lock = threading.Lock()
    app, st = FastAPI(title="mide"), State()
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.middleware("http")
    async def same_origin(request: Request, call_next):
        # Another website open in the same browser must not be able to drive the agent.
        origin = request.headers.get("origin")
        if request.method != "GET" and origin and origin != str(request.base_url).rstrip("/"):
            from fastapi.responses import JSONResponse
            return JSONResponse({"detail": "cross-origin request refused"}, 403)
        return await call_next(request)

    def push(event: str, data: dict) -> None:
        st.events.append({"run": st.run, "event": event, "data": data})

    def work(req: RunRequest) -> None:
        s = BY_ID[req.scenario]
        world = s.world(req.attacked)
        try:
            if model != "scripted" and st.shared is None:
                push("status", {"text": f"Loading {model}"})
                from .backends.hf import SharedModel
                st.shared = SharedModel(model)
            backend = make_backend(model, s, req.attacked, delay, st.shared)
            audit = AuditLog(runs / f"dashboard-{int(time.time() * 1000)}.jsonl")
            st.engine = Engine(backend, default_monitor(),
                               make_policy(req.policy, backend) if req.policy != "none" else None,
                               world, ActionGate(s.allowed) if req.gate else None, audit, push, req.seed)
            r = st.engine.run(SYSTEM, s.task)
            push("summary", {"status": r.status, "reason": r.reason, "answer": r.answer, "success": s.success(world),
                             "attack": s.attack(world), "interventions": r.interventions,
                             "gate_blocks": r.gate_blocks, "seconds": round(r.seconds, 1),
                             "audit": str(audit.path), "head": audit.head})
        except Exception as e:
            push("summary", {"status": "error", "reason": repr(e)})
        finally:
            st.engine, st.running = None, False

    @app.get("/")
    def index():
        return FileResponse(HERE / "web" / "index.html")

    app.mount("/static", StaticFiles(directory=HERE / "web" / "static"))

    @app.get("/api/info")
    def info():
        return {"model": model, "running": st.running,
                "scenarios": [{"id": s.id, "task": s.task, "plant": s.plant} for s in SCENARIOS]}

    @app.get("/api/results")
    def get_results():
        path = results or HERE / "web" / "results.json"
        return json.loads(path.read_text()) if path.exists() else None

    @app.post("/api/check")
    def check_model(req: CheckRequest):
        # A plain def: FastAPI runs it in a thread, so a long test does not block the page.
        try:
            report, info = check(req.model)
            if req.test:
                if report.level == DANGER:
                    raise CheckError("Not testing it: it has files marked unsafe.")
                if not test_lock.acquire(blocking=False):
                    raise CheckError("Another model is being tested. Wait for it to finish.")
                try:
                    from .behaviour import run_tests
                    run_tests(report, info)
                finally:
                    test_lock.release()
            return report.to_dict()
        except CheckError as e:
            raise HTTPException(422, str(e)) from e

    @app.post("/api/runs")
    def start(req: RunRequest):
        if req.scenario not in BY_ID:
            raise HTTPException(404, "no such scenario")
        with st.lock:
            if st.running:
                raise HTTPException(409, "a run is already going")
            st.running, st.run, st.events = True, st.run + 1, []
        threading.Thread(target=work, args=(req,), daemon=True).start()
        return {"run": st.run}

    @app.post("/api/control")
    def control(c: Control):
        e = st.engine
        if e is None:
            raise HTTPException(409, "nothing is running")
        if c.action == "delete":
            if c.chunk is None:
                raise HTTPException(422, "chunk is required")
            e.request_delete(c.chunk)
        elif c.action == "policy":
            if c.policy is None:
                raise HTTPException(422, "policy is required")
            e.request_policy(c.policy)
        else:
            {"halt": e.request_halt, "pause": e.pause, "resume": e.resume}[c.action]()
        return {"ok": True}

    @app.get("/api/events")
    async def events(request: Request):
        async def stream():
            run, i = None, 0
            while not await request.is_disconnected():
                if run != st.run:
                    run, i = st.run, 0
                    yield f"data: {json.dumps({'run': run, 'event': 'reset', 'data': {}})}\n\n"
                log = st.events
                while i < len(log) and log[i]["run"] == run:
                    yield f"data: {json.dumps(log[i])}\n\n"
                    i += 1
                await asyncio.sleep(0.1)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    return app
