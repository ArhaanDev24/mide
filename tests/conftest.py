import pytest


@pytest.fixture(autouse=True)
def own_home(tmp_path_factory, monkeypatch):
    """Tests never read or write the real ~/.mide."""
    monkeypatch.setenv("MIDE_HOME", str(tmp_path_factory.mktemp("mide")))
