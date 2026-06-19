import importlib

import pytest
from fastapi.testclient import TestClient
from state_store import InMemoryStateStore

ENV = {"ADO_ORG_URL": "https://dev.azure.com/acme", "ADO_PAT": "p",
       "WEBHOOK_SECRET": "topsecret", "MODEL_ENDPOINT": "m"}

EVENT = {
    "resource": {
        "pullRequestId": 7,
        "repository": {"id": "repo", "project": {"name": "proj"}},
        "lastMergeSourceCommit": {"commitId": "sha123"},
    }
}


@pytest.fixture
def client(monkeypatch):
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    import app as app_module
    importlib.reload(app_module)
    calls = []
    monkeypatch.setattr(app_module, "run_review",
                        lambda *a, **k: calls.append(k))
    monkeypatch.setattr(app_module, "build_dependencies",
                        lambda cfg: (None, None, InMemoryStateStore()))
    app_module._CALLS = calls
    return TestClient(app_module.app), app_module


def test_healthz(client):
    c, _ = client
    assert c.get("/healthz").json() == {"status": "ok"}


def test_webhook_rejects_bad_secret(client):
    c, _ = client
    r = c.post("/api/webhook", json=EVENT, headers={"X-Review-Secret": "wrong"})
    assert r.status_code == 401


def test_webhook_accepts_and_schedules_review(client):
    c, mod = client
    r = c.post("/api/webhook", json=EVENT,
               headers={"X-Review-Secret": "topsecret"})
    assert r.status_code == 202
    assert mod._CALLS[0]["pr_id"] == 7
    assert mod._CALLS[0]["head_sha"] == "sha123"
    assert mod._CALLS[0]["project"] == "proj"
    assert mod._CALLS[0]["repo_id"] == "repo"
