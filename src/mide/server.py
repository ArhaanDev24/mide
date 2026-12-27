"""Local dashboard. One run at a time, no login, so it only answers requests made to localhost."""
from __future__ import annotations

import asyncio
import json
import threading
import time
from importlib.util import find_spec
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .audit import AuditLog
from .chat import MODELS, ChatSession, Document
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
    deep: bool = False


class LoadRequest(BaseModel):
    model: str
    label: str | None = None


class Doc(BaseModel):
    name: str = Field(max_length=200)
    text: str = Field(max_length=400_000)
    plants: list[dict] = []


class ChatRequest(BaseModel):
    text: str = Field(max_length=40_000)
    documents: list[Doc] = Field(default=[], max_length=8)
    thinking: bool = True


class Decision(BaseModel):
    action: Literal["bridge", "rethink", "keep", "stop"]
    text: str | None = Field(default=None, max_length=1000)
    always: bool = False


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
        self.chat: list[dict] = []
        self.found: list = []
        self.compared = False


def create_app(model: str, results: Path | None = None, runs: Path = Path("runs"), delay: float = 0.6,
               chat: str | None = None, label: str | None = None) -> FastAPI:
    """`chat` is a model to load at once, chosen in the terminal. `label` is what to call it."""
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

    session = ChatSession(lambda event, data: st.chat.append({"event": event, "data": data}), runs)
    busy = threading.Lock()
    finding, comparing = threading.Lock(), threading.Lock()

    def background(job) -> None:
        if not busy.acquire(blocking=False):
            raise HTTPException(409, "mide is still busy with the last thing you asked for.")

        def go():
            try:
                job()
            except CheckError as e:
                st.chat.append({"event": "problem", "data": {"text": str(e)}})
            except MemoryError:
                st.chat.append({"event": "problem", "data": {"text": "Your computer ran out of memory. Try a smaller model."}})
            except Exception as e:
                st.chat.append({"event": "problem", "data": {"text": f"Something broke: {e!r}"}})
            finally:
                busy.release()
        threading.Thread(target=go, daemon=True).start()

    @app.get("/api/chat/info")
    def chat_info():
        return {"model": session.model, "models": MODELS, "full": find_spec("torch") is not None, "busy": busy.locked()}

    def load(model: str, name: str | None = None) -> None:
        def job():
            session.load(model, name)
            st.chat.append({"event": "ready", "data": {"model": session.model}})
        background(job)

    @app.post("/api/chat/load")
    def chat_load(req: LoadRequest):
        load(req.model, req.label)
        return {"ok": True}

    @app.get("/api/chat/found")
    def chat_found(deep: bool = False):
        """Models on this computer. The quick answer comes first; `deep` waits for the weight comparison."""
        from .discover import compare_all, examine, find_models
        with finding:
            if not st.found:
                st.found = [examine(f) for f in find_models()]
        if deep:  # slow, so it must not hold up the quick answer
            with comparing:
                if not st.compared:
                    compare_all(st.found)
                    st.compared = True
        return [f.to_dict() for f in st.found]

    @app.post("/api/chat/document")
    def chat_document(doc: Doc):
        return {"name": doc.name, "text": doc.text, "plants": session.read(doc.name, doc.text).plants}

    @app.post("/api/chat/clean")
    def chat_clean(doc: Doc):
        try:
            return {"name": doc.name, "text": session.clean(Document(doc.name, doc.text, doc.plants)).text, "plants": []}
        except TypeError as e:
            raise HTTPException(422, "Those findings don't match.") from e

    @app.post("/api/chat/send")
    def chat_send(req: ChatRequest):
        if not req.text.strip():
            raise HTTPException(422, "Write something first.")
        if not session.ready:
            raise HTTPException(409, "Pick a model first.")
        background(lambda: session.send(req.text, [Document(d.name, d.text) for d in req.documents], req.thinking))
        return {"ok": True}

    @app.post("/api/chat/decide")
    def chat_decide(d: Decision):
        session.decide(d.action, d.text, d.always)
        return {"ok": True}

    @app.post("/api/chat/stop")
    def chat_stop():
        session.stop()
        return {"ok": True}

    @app.post("/api/chat/new")
    def chat_new():
        if busy.locked():
            raise HTTPException(409, "Stop the current reply first.")
        session.reset()
        st.chat.clear()
        return {"ok": True}

    @app.get("/api/chat/events")
    async def chat_events(request: Request):
        async def stream():
            i = 0
            while not await request.is_disconnected():
                if i > len(st.chat):
                    i = 0
                while i < len(st.chat):
                    yield f"data: {json.dumps(st.chat[i])}\n\n"
                    i += 1
                await asyncio.sleep(0.08)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    if chat:
        load(chat, label)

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
            if req.deep:
                from .fingerprint import deep_check
                deep_check(report, info)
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
