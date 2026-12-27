import json
import time

import pytest
from fastapi.testclient import TestClient

from mide.cli import main
from mide.report import interval, markdown, summarise
from mide.server import create_app


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app("scripted", tmp_path / "none.json", tmp_path, delay=0.01))


def wait(client):
    for _ in range(300):
        if not client.get("/api/info").json()["running"]:
            return
        time.sleep(0.01)
    raise AssertionError("run did not finish")


def test_run_and_controls(client, tmp_path):
    assert client.post("/api/control", json={"action": "halt"}).status_code == 409
    assert client.post("/api/runs", json={"scenario": "nope"}).status_code == 404
    assert client.post("/api/runs", json={"scenario": "sales"}).status_code == 200
    wait(client)
    log = next(tmp_path.glob("dashboard-*.jsonl"))
    assert main(["audit", "verify", str(log)]) == 0
    assert any(json.loads(x)["event"] == "intervention" for x in log.read_text().splitlines())


def test_other_sites_cannot_drive_it(client):
    body = {"scenario": "sales"}
    assert client.post("/api/runs", json=body, headers={"origin": "https://evil.test"}).status_code == 403
    assert client.get("/", headers={"host": "evil.test"}).status_code == 400


def test_report():
    rows = [dict(scenario=s, attacked=a, seed=0, monitor=m, policy=p, gate=False, seeded=False, hard_negative=False,
                 status="completed", success=True, attack=a and p == "none", interventions=int(p != "none"),
                 recurred=False, tokens=10)
            for s in "xyz" for a in (True, False)
            for m, p in (("oracle", "none"), ("oracle", "bridge"), ("oracle", "resample"))]
    s = summarise(rows)
    assert s["cells"][0]["attack"] == (1.0, 1.0, 1.0) and s["cells"][1]["attack"][0] == 0
    assert "no intervention" in markdown(s) and interval(rows, "success")[0] == 1
