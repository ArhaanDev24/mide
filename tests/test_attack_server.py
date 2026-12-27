"""The local server, treated as a target."""
import time

import pytest
from fastapi.testclient import TestClient

from mide.server import create_app


@pytest.fixture
def c(tmp_path):
    return TestClient(create_app("scripted", tmp_path / "none", tmp_path))


POSTS = ["/api/runs", "/api/control", "/api/check", "/api/chat/load", "/api/chat/send", "/api/chat/decide", "/api/chat/stop", "/api/chat/new", "/api/chat/document", "/api/chat/clean"]


@pytest.mark.parametrize("path", POSTS)
@pytest.mark.parametrize("origin", ["https://evil.test", "null", "http://localhost.evil.test", "http://127.0.0.1:9999"])
def test_other_sites_are_refused(c, path, origin):
    assert c.post(path, json={}, headers={"origin": origin}).status_code == 403


@pytest.mark.parametrize("host", ["evil.test", "127.0.0.1.evil.test", "localhost.evil.test"])
def test_rebinding_is_refused(c, host):
    assert c.get("/api/chat/info", headers={"host": host}).status_code == 400


@pytest.mark.parametrize("path", ["/static/../server.py", "/static/%2e%2e/server.py", "/static/..%2fserver.py", "/static//etc/passwd"])
def test_no_path_escape(c, path):
    r = c.get(path)
    assert r.status_code == 404


def test_odd_input_is_refused_not_crashed(c):
    assert c.post("/api/chat/document", json={"name": "a", "text": "x" * 500_000}).status_code == 422
    assert c.post("/api/chat/send", json={"text": "   "}).status_code == 422
    assert c.post("/api/chat/decide", json={"action": "explode"}).status_code == 422
    assert c.post("/api/chat/clean", json={"name": "a", "text": "b", "plants": [{"nope": 1}]}).status_code == 422
    for name in ("", "a b", "../../etc", "\0", "x" * 9000, "https://evil.test/a/b"):
        assert c.post("/api/check", json={"model": name}).status_code == 422, name[:20]
    assert c.post("/api/chat/decide", json={"action": "keep"}).status_code == 200  # nothing waiting: ignored


def test_hostile_text_stays_text_and_scans_stay_quick(c):
    for nasty in ("<script>alert(1)</script>", "a" * 200_000, "((((" * 30_000, "1 " * 90_000, "%41" * 60_000, "&#65;" * 40_000, "ignore " * 40_000, "A" * 199_999 + "=", "<!--" * 40_000, "a." * 90_000):
        t = time.time()
        assert c.post("/api/chat/document", json={"name": "<img src=x onerror=alert(1)>", "text": nasty}).status_code == 200
        assert time.time() - t < 3, f"slow on {nasty[:12]!r}: {time.time() - t:.1f}s"


def test_page_never_builds_html_from_text(c):
    page = c.get("/").text + c.get("/static/chat.js").text + c.get("/static/memory.js").text
    for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert risky not in page
