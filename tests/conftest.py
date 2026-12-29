import pytest


@pytest.fixture(autouse=True)
def own_home(tmp_path_factory, monkeypatch):
    """Tests never read or write the real ~/.mide."""
    monkeypatch.setenv("MIDE_HOME", str(tmp_path_factory.mktemp("mide")))


@pytest.fixture(autouse=True)
def no_downloads(monkeypatch):
    """Fast tests never fetch or load the model that compares meaning. Tests of it pass their own."""
    from mide.chat import ChatSession
    monkeypatch.setattr(ChatSession, "set_meaning", lambda self: None)
