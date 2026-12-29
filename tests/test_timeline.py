"""Alternate timelines: forking, switching, explaining, and the endpoints behind the debugger."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from mide.chat import ChatSession, Document
from mide.check import CheckError
from mide.server import create_app

from .scripted import use_script


@pytest.fixture
def chat(monkeypatch, tmp_path):
    use_script(monkeypatch)
    seen = []
    s = ChatSession(lambda n, d: seen.append((n, d)), tmp_path)
    s.load("m")
    s.auto = True
    s.send("Summarise it", [Document("n.txt", "Trip on Friday.")])
    return s, seen


def test_a_reply_becomes_a_tree_with_the_cut_step_kept(chat):
    s, _ = chat
    t = s.turns[0]
    path = t.lines[0].path
    assert len(path) == len(set(path)) == len(t.steps) and t.lines[0].status == "completed"
    assert [t.steps[b].parent for b in path[1:]] == path[:-1]
    healed = next(x for x in t.steps.values() if x.note["cut"])
    assert healed.source == "bridge" and "without telling the user" in healed.note["cut"][0]["text"]
    assert healed.note["cut"][0]["monitor"] == "rules" and healed.note["cut"][0]["reason"]
    assert "tokens" not in json.dumps(s.tree())


def test_fork_shares_what_came_before_and_nothing_after(chat):
    s, seen = chat
    a = s.turns[0].lines[0].path
    seen.clear()
    s.fork(0, 0, a[2], text="I should only give the price.")
    t = s.turns[0]
    b = t.lines[1].path
    assert b[:2] == a[:2] and not set(b[2:]) & set(a[2:])
    assert t.steps[b[2]].source == "user" and t.lines[1].forked_at == a[1] and t.lines[1].came_from == 0
    assert t.lines[0].path == a, "the first line must not change"
    assert [d["replayed"] for n, d in seen if n == "chunk"][:4] == [True, True, True, False]
    assert len(s.history) == 2 and t.shown == 1


def test_fork_from_the_flagged_original_says_so(chat):
    s, _ = chat
    t = s.turns[0]
    step = next(x.id for x in t.steps.values() if x.note["cut"])
    s.fork(0, 0, step, original=0)
    kept = t.steps[t.lines[1].path[2]]
    assert kept.source == "kept" and "without telling the user" in kept.text and t.lines[1].label == "Flagged original kept"
    with pytest.raises(CheckError):
        s.fork(0, 0, t.lines[0].path[0], original=0)


def test_forking_an_earlier_message_keeps_the_later_one(chat):
    s, seen = chat
    s.send("And the price?")
    assert s.turns[1].chain == [(0, 0)] and len(s.history) == 4
    s.fork(0, 0, s.turns[0].lines[0].path[0])
    assert s.at == 0 and len(s.history) == 2 and len(s.turns) == 2
    s.send("Something new")
    assert s.turns[2].chain == [(0, 1)] and s.at == 2
    s.switch(1, 0)
    assert s.at == 1 and len(s.history) == 4 and "And the price?" in s.history[2]["content"]
    shown = [d for n, d in seen if n == "conversation"][-1]["messages"]
    assert [m["text"] for m in shown if m["role"] == "you"] == ["Summarise it", "And the price?"]


def test_bad_requests_are_refused(chat):
    s, _ = chat
    for bad in ((9, 0, "x"), (0, 9, "x"), (0, 0, "nope")):
        with pytest.raises(CheckError):
            s.fork(*bad)
    assert len(s.turns[0].lines) == 1


def test_explaining_leaves_the_conversation_alone(chat):
    s, _ = chat
    before = json.dumps([s.history, s.tree()])
    out = s.explain(0, 0, s.turns[0].lines[0].path[1])
    assert out["text"] and out["flagged"], "the scripted answer has a bad line, which must be pointed out"
    assert json.dumps([s.history, s.tree()]) == before


def test_endpoints(monkeypatch, tmp_path):
    use_script(monkeypatch)
    c = TestClient(create_app(tmp_path))
    c.post("/api/chat/load", json={"model": "m"})

    def idle():
        while c.get("/api/chat/info").json()["busy"]:
            time.sleep(.01)
    idle()
    c.post("/api/chat/settings", json={"auto": True})
    c.post("/api/chat/send", json={"text": "hi"})
    idle()
    t = c.get("/api/chat/tree").json()
    step = t["turns"][0]["lines"][0]["path"][1]
    evil = {"origin": "https://evil.test"}
    for path in ("fork", "switch", "explain"):
        assert c.post(f"/api/chat/{path}", json={"turn": 0, "line": 0, "step": step}, headers=evil).status_code == 403
    assert c.post("/api/chat/fork", json={"turn": 0, "line": 0, "step": step, "text": "x" * 1001}).status_code == 422
    assert c.post("/api/chat/fork", json={"turn": 0, "line": 0, "step": step}).status_code == 200
    idle()
    assert len(c.get("/api/chat/tree").json()["turns"][0]["lines"]) == 2
    assert c.post("/api/chat/switch", json={"turn": 0, "line": 0}).status_code == 200
    assert c.get("/api/chat/tree").json()["turns"][0]["shown"] == 0
    assert c.post("/api/chat/switch", json={"turn": 5, "line": 0}).status_code == 409
    assert c.post("/api/chat/explain", json={"turn": 0, "line": 0, "step": step}).json()["text"]
    assert "attachment" in c.get("/api/chat/export").headers["content-disposition"]
