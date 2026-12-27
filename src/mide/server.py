"""The web chat. It has no login, so it only answers requests made to localhost."""
from __future__ import annotations

import asyncio
import json
import threading
from importlib.util import find_spec
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .chat import MODELS, ChatSession, Document
from .check import DANGER, CheckError, check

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
    action: Literal["bridge", "rethink", "keep", "stop"]
    text: str | None = Field(default=None, max_length=1000)
    always: bool = False


class State:
    def __init__(self):
        self.chat: list[dict] = []
        self.found: list = []
        self.compared = False


def create_app(runs: Path = Path("runs"), chat: str | None = None, label: str | None = None) -> FastAPI:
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

    @app.get("/")
    def index():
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
