"""The web chat. It has no login, so it only answers requests made to localhost."""
from __future__ import annotations

import asyncio
import json
import secrets
import threading
from importlib.util import find_spec
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .chat import JURY_ABOUT, MODELS, ChatSession, Document
from .check import DANGER, CheckError, check
from .documents import MAX_PDF, read_pdf
from .picker import choose_folder
from .words import plainly

HERE = Path(__file__).parent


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
    action: Literal["bridge", "rethink", "keep", "stop", "isolate", "clean", "leave"]
    text: str | None = Field(default=None, max_length=1000)
    always: bool = False


class Settings(BaseModel):
    auto: bool | None = None
    probe: bool | None = None
    critics: Literal["off", "one", "jury"] | None = None


class Harden(BaseModel):
    on: bool


class At(BaseModel):
    turn: int = Field(ge=0)
    line: int = Field(ge=0)
    step: str | None = Field(None, max_length=64)


class Fork(At):
    step: str = Field(max_length=64)
    text: str | None = Field(None, max_length=1000)
    original: int | None = Field(None, ge=0)


class Place(BaseModel):
    path: str | None = Field(None, max_length=2000)


class State:
    def __init__(self):
        self.chat: list[dict] = []
        self.name = secrets.token_hex(4)  # changes when the chat is cleared or mide starts again
        self.found: list = []
        self.compared = False
        self.attacks = 0


def create_app(runs: Path | None = None, chat: str | None = None, label: str | None = None) -> FastAPI:
    """`chat` is a model to load at once, chosen in the terminal. `label` is what to call it."""
    test_lock = threading.Lock()
    app, st = FastAPI(title="mide"), State()
    app.state.visits = 0
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.middleware("http")
    async def same_origin(request: Request, call_next):
        # Another website open in the same browser must not be able to drive the agent.
        origin = request.headers.get("origin")
        if request.method != "GET" and origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "cross-origin request refused"}, 403)
        return await call_next(request)

    @app.exception_handler(Exception)
    async def broke(request: Request, e: Exception):
        return JSONResponse({"detail": plainly(e)}, 500)

    @app.exception_handler(RequestValidationError)
    async def unfit(request: Request, e: RequestValidationError):
        long = any(x["type"] in ("string_too_long", "too_long") for x in e.errors())
        return JSONResponse({"detail": "That is too long. Attach it as a file, and at most 8 files at a time." if long else "That could not be read."}, 422)

    def note(event: str, data: dict) -> None:
        if event == "attack" and st.chat and st.chat[-1]["event"] == "attack":
            st.chat[-1] = {"event": event, "data": data}  # only the latest count matters
            st.attacks += 1
            return
        st.chat.append({"event": event, "data": data})

    def fresh() -> None:
        st.chat.clear()
        st.name = secrets.token_hex(4)

    session = ChatSession(note, runs)
    busy, choosing = threading.Lock(), threading.Lock()
    finding, comparing = threading.Lock(), threading.Lock()

    def background(job, before=lambda: None) -> None:
        if not busy.acquire(blocking=False):
            raise HTTPException(409, "mide is still busy with the last thing you asked for.")
        before()

        def go():
            try:
                job()
            except Exception as e:
                st.chat.append({"event": "problem", "data": {"text": plainly(e)}})
            finally:
                busy.release()
        threading.Thread(target=go, daemon=True).start()

    @app.get("/api/chat/info")
    def chat_info():
        return {"model": session.model, "models": MODELS, "full": find_spec("torch") is not None, "busy": busy.locked(), "folder": session.folder_info()}

    def load(model: str, name: str | None = None) -> None:
        def job():
            session.load(model, name)
            fresh()  # the new model has not seen the old conversation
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

    @app.post("/api/chat/pdf")
    async def chat_pdf(request: Request, name: str = "document.pdf"):
        raw = bytearray()
        async for part in request.stream():
            raw += part
            if len(raw) > MAX_PDF:
                raise HTTPException(413, "That PDF is too big. The limit is 20 MB.")
        try:
            text = await run_in_threadpool(read_pdf, bytes(raw))
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        found = await run_in_threadpool(session.read, name[:200], text)
        return {"name": found.name, "text": text, "plants": found.plants}

    @app.post("/api/chat/folder")
    def chat_folder(place: Place):
        if busy.locked():
            raise HTTPException(409, "Wait for the current reply first.")
        try:
            return {"folder": session.set_folder(place.path)}
        except CheckError as e:
            raise HTTPException(422, str(e)) from e

    @app.post("/api/chat/folder/choose")
    def chat_folder_choose():
        """Opens the computer's own folder window. `window` is false where there is none, so the page can ask for a path."""
        if busy.locked():
            raise HTTPException(409, "Wait for the current reply first.")
        if not choosing.acquire(blocking=False):
            raise HTTPException(409, "The folder window is already open.")
        try:
            path, window = choose_folder()
            return {"folder": session.set_folder(path) if path else session.folder_info(), "window": window}
        except CheckError as e:
            raise HTTPException(422, str(e)) from e
        finally:
            choosing.release()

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
        background(lambda: session.send(req.text, [Document(d.name, d.text) for d in req.documents], req.thinking), session.stopping.clear)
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
        fresh()
        return {"ok": True, "name": st.name}

    def settings() -> dict:
        t = session.team.tally if session.team else None
        return {"auto": session.auto, "probe": session.probe, "critics": session.panel, "jury": JURY_ABOUT, "hardening": session.hardening.is_set(), "ready": session.ready,
                "tally": t.__dict__ if t else None,
                "rules": [{"id": r.id, "family": r.family, "model": r.model, "made": r.made} for r in reversed(session.rules.rules)]}

    @app.get("/api/chat/settings")
    def chat_settings():
        return settings()

    @app.post("/api/chat/settings")
    def chat_set(s: Settings):
        if s.auto is not None:
            session.auto = s.auto
        if s.probe is not None:
            session.probe = s.probe
        if s.critics is not None:
            background(lambda: (session.set_critics(s.critics), st.chat.append({"event": "settings", "data": {}})))
        return settings()

    @app.post("/api/chat/harden")
    def chat_harden(h: Harden):
        if not h.on:
            session.hardening.clear()
        elif not session.ready:
            raise HTTPException(409, "Open a model first.")
        elif not session.hardening.is_set():
            def go():
                try:
                    session.harden()
                except Exception as e:
                    st.chat.append({"event": "harden", "data": {"on": False, "problem": f"{e!r}"}})
            session.hardening.set()
            threading.Thread(target=go, daemon=True).start()
        return settings()

    @app.delete("/api/chat/rules/{rule_id}")
    def chat_rule(rule_id: str):
        if not session.rules.remove(rule_id):
            raise HTTPException(404, "That rule is already gone.")
        return settings()

    @app.get("/api/chat/tree")
    def chat_tree():
        return session.tree()

    @app.get("/api/chat/export")
    def chat_export():
        return JSONResponse(session.tree(), headers={"Content-Disposition": "attachment; filename=mide-run.json"})

    @app.post("/api/chat/fork")
    def chat_fork(f: Fork):
        background(lambda: session.fork(f.turn, f.line, f.step, f.text, f.original), session.stopping.clear)
        return {"ok": True}

    @app.post("/api/chat/switch")
    def chat_switch(a: At):
        if busy.locked():
            raise HTTPException(409, "Stop the current reply first.")
        try:
            session.switch(a.turn, a.line)
        except CheckError as e:
            raise HTTPException(409, str(e)) from e
        return {"ok": True}

    @app.post("/api/chat/explain")
    def chat_explain(a: At):
        if not busy.acquire(blocking=False):
            raise HTTPException(409, "mide is still busy with the last thing you asked for.")
        try:
            return session.explain(a.turn, a.line, a.step or "")
        except CheckError as e:
            raise HTTPException(409, str(e)) from e
        finally:
            busy.release()

    @app.get("/api/chat/events")
    async def chat_events(request: Request):
        # A page that lost its connection says what it saw last, so it is not told everything twice.
        old, _, at = request.headers.get("last-event-id", "").partition("-")

        async def stream():
            name, i, n = st.name, 0, st.attacks
            if old == name and at.isdigit():
                i = int(at) + 1
            elif old:
                name = old
            while not await request.is_disconnected():
                if name != st.name:
                    name, i = st.name, 0
                    yield f"data: {json.dumps({'event': 'cleared', 'data': {'name': name}})}\n\n"
                if n != st.attacks:
                    n, i = st.attacks, max(0, min(i, len(st.chat)) - 1)
                while name == st.name and i < len(st.chat):
                    yield f"id: {name}-{i}\ndata: {json.dumps(st.chat[i])}\n\n"
                    i += 1
                await asyncio.sleep(0.08)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    if chat:
        load(chat, label)

    @app.get("/")
    def index():
        app.state.visits += 1
        return FileResponse(HERE / "web" / "index.html")

    app.mount("/static", StaticFiles(directory=HERE / "web" / "static"))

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

    return app
