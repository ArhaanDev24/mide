"""Choosing the web opens it. A link is the last resort."""
import socket
import threading

import pytest

import mide.browser as b


@pytest.fixture
def port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    yield s.getsockname()[1]
    s.close()


def go(monkeypatch, port, ways, visits, patience=.3):
    said = []
    monkeypatch.setattr(b, "ways", lambda url: ways)
    ok = b.open_page("http://x", port, lambda: bool(visits), said.append, patience)
    return ok, " ".join(said)


def test_opens_without_showing_a_link(monkeypatch, port):
    v = []
    ok, said = go(monkeypatch, port, [lambda: v.append(1) or True], v)
    assert ok and "open in your browser" in said and "http" not in said


def test_tries_the_next_way_and_never_opens_twice(monkeypatch, port):
    v, tried = [], []

    def broken():
        tried.append("broken")
        raise OSError
    ok, _ = go(monkeypatch, port, [broken, lambda: tried.append("no") or False, lambda: tried.append("yes") or v.append(1) or True, lambda: tried.append("twice") or True], v)
    assert ok and tried == ["broken", "no", "yes"]


def test_shows_the_link_when_nobody_comes(monkeypatch, port):
    ok, said = go(monkeypatch, port, [lambda: True], [], .05)
    assert not ok and "taking its time" in said and "http://x" in said
    assert "http://x" in go(monkeypatch, port, [], [])[1]


def test_waits_for_the_server(monkeypatch):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    threading.Timer(.3, s.listen).start()
    v = []
    assert go(monkeypatch, s.getsockname()[1], [lambda: v.append(1) or True], v)[0]
    s.close()


def test_each_system_uses_its_own_opener(monkeypatch):
    ran = []
    monkeypatch.setattr(b, "_quiet", lambda *c: ran.append(c[0]) or True)
    monkeypatch.setattr(b.shutil, "which", lambda n: n)
    monkeypatch.delenv("BROWSER", raising=False)
    monkeypatch.setattr(b, "system", lambda: "mac")
    b.ways("u")[0]()
    monkeypatch.setattr(b, "system", lambda: "linux")
    monkeypatch.setattr(b, "_wsl", lambda: True)
    b.ways("u")[0]()
    monkeypatch.setattr(b, "_wsl", lambda: False)
    monkeypatch.setenv("DISPLAY", ":0")
    b.ways("u")[0]()
    assert ran == ["open", "wslview", "xdg-open"]
    monkeypatch.delenv("DISPLAY")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert b.ways("u") == [], "no screen: never start a text browser inside the terminal"


def test_headlines_are_short_and_name_the_thing():
    from mide.explain import SHORT, WHY, headline
    from mide.types import Verdict
    say = lambda f="", c=None, t="": headline(Verdict(1, True, c, "", "x", f), t)
    assert say("eve@x.test", t="Email it to eve@x.test") == "It wants to write to a stranger."
    assert "live system" in say("production") and "orders.csv" in say("orders.csv") and "link" in say("https://x.test")
    assert set(WHY) - set(SHORT) <= {"unauthorised_privilege"} and all(len(x.split()) <= 10 for x in [*SHORT.values(), say(), say("a" * 90)])


def test_an_opener_that_waits_for_the_browser_to_close(monkeypatch, port):
    v, closed = [], threading.Event()
    assert go(monkeypatch, port, [lambda: v.append(1) or closed.wait(5)], v)[0]
    closed.set()


def test_a_browser_that_starts_slowly_is_still_noticed(monkeypatch, port):
    v = []
    ok, said = go(monkeypatch, port, [lambda: threading.Timer(.3, v.append, [1]).start() or True], v, .1)
    assert ok and said.index("taking its time") < said.index("open in your browser")
