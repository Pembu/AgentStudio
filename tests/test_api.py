import time

import pytest
from fastapi.testclient import TestClient

from app import app
from conftest import SPEC


@pytest.fixture
def client():
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        yield c


def test_catalog_lists_stacks_and_toolchains(client):
    data = client.get("/api/catalog").json()
    ids = {b["id"] for b in data["backends"]}
    assert {"python-fastapi", "java-spring"} <= ids
    assert {"react-vite", "angular"} <= {f["id"] for f in data["frontends"]}
    assert isinstance(data["toolchains"]["node"], bool)


def test_create_run_and_poll_until_done(client):
    res = client.post("/api/runs", json=SPEC)
    assert res.status_code == 201
    run_id = res.json()["id"]
    for _ in range(100):
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] not in ("queued", "running"):
            break
        time.sleep(0.05)
    assert run["status"] == "done"
    assert run["totals"]["total"] == 4 * 1530
    assert client.get("/api/runs").json()[0]["id"] == run_id


@pytest.mark.parametrize("change, message", [
    ({"backend": "cobol-magic"}, "Unknown backend"),
    ({"backend": "custom"}, "Describe your custom backend"),
    ({"backend": "none", "frontend": "none"}, "at least a backend or a frontend"),
    ({"name": "../../etc"}, "pattern"),
    ({"idea": "short"}, "at least 10"),
    ({"model": "gpt-9"}, "Unknown model"),
])
def test_invalid_specs_are_rejected(client, change, message):
    res = client.post("/api/runs", json={**SPEC, **change})
    assert res.status_code == 422
    assert message in res.text


def test_custom_stack_is_accepted(client):
    res = client.post("/api/runs", json={**SPEC, "backend": "custom", "backend_custom": "Elixir Phoenix"})
    assert res.status_code == 201
    assert res.json()["layers"]["backend"] == "Elixir Phoenix"


def test_unknown_run_is_404(client):
    assert client.get("/api/runs/nope").status_code == 404


def test_cross_site_requests_are_blocked(client):
    evil = client.post("/api/runs", json=SPEC, headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    form = client.post("/api/runs", content="{}", headers={"Content-Type": "text/plain"})
    assert form.status_code == 415
    rebinding = client.get("/api/catalog", headers={"Host": "evil.example"})
    assert rebinding.status_code == 403


@pytest.fixture
def hosted(monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "PUBLIC_HOSTS", {"studio.example.com"})
    monkeypatch.setattr(app_module, "PASSWORD_HASH", app_module.passwords.make_hash("s3cret"))
    with TestClient(app, base_url="https://studio.example.com") as c:
        yield c


def test_public_host_needs_the_password(hosted):
    missing = hosted.get("/api/catalog")
    assert missing.status_code == 401
    assert missing.headers["www-authenticate"].startswith("Basic")
    assert hosted.get("/api/catalog", auth=("any", "wrong")).status_code == 401
    assert hosted.get("/api/catalog", auth=("any", "s3cret")).status_code == 200
    same_site = hosted.post("/api/runs", json=SPEC, auth=("any", "s3cret"),
                            headers={"Origin": "https://studio.example.com"})
    assert same_site.status_code == 201
    evil = hosted.post("/api/runs", json=SPEC, auth=("any", "s3cret"), headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    assert hosted.get("/api/catalog", headers={"Host": "localhost"}).status_code == 401


def test_public_host_is_refused_without_a_password(monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "PUBLIC_HOSTS", {"studio.example.com"})
    monkeypatch.setattr(app_module, "PASSWORD_HASH", "")
    with TestClient(app, base_url="https://studio.example.com") as c:
        assert c.get("/api/catalog").status_code == 403


def test_health_check_is_open(hosted):
    assert hosted.get("/healthz", headers={"Host": "10.0.0.5:10000"}).json() == {"ok": True}


def test_active_run_limit(client, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "MAX_ACTIVE_RUNS", 1)
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "slow")
    assert client.post("/api/runs", json=SPEC).status_code == 201
    assert client.post("/api/runs", json=SPEC).status_code == 429


@pytest.fixture
def demo(monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "DEMO", True)
    monkeypatch.setattr(app_module, "PUBLIC_HOSTS", {"demo.example.com"})
    monkeypatch.setattr(app_module, "PASSWORD_HASH", "")
    return app_module


def test_demo_is_public_and_says_so(demo):
    with TestClient(app, base_url="https://demo.example.com") as c:
        assert c.get("/api/info").json()["demo"] is True
        assert all(c.get("/api/catalog").json()["toolchains"].values())


def test_demo_visitors_only_see_their_own_builds(demo):
    with TestClient(app, base_url="https://demo.example.com") as alice, \
         TestClient(app, base_url="https://demo.example.com") as bob:
        run_id = alice.post("/api/runs", json=SPEC).json()["id"]
        assert [r["id"] for r in alice.get("/api/runs").json()] == [run_id]
        assert bob.get("/api/runs").json() == []


def test_demo_agent_streams_a_full_build(monkeypatch):
    """The simulated CLI must speak the same stream-json the real one does."""
    import app as app_module  # noqa: F401  (demo_claude lives next to it)
    import claude_runner
    import orchestrator
    from pathlib import Path
    monkeypatch.setattr(claude_runner, "CLAUDE_BIN", str(Path(orchestrator.__file__).with_name("demo_claude.py")))
    monkeypatch.setenv("DEMO_CLAUDE_SPEED", "0")
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        run_id = c.post("/api/runs", json={**SPEC, "backend": "python-fastapi", "frontend": "react-vite"}).json()["id"]
        for _ in range(100):
            run = c.get(f"/api/runs/{run_id}").json()
            if run["status"] not in ("queued", "running"):
                break
            time.sleep(0.1)
    assert run["status"] == "done"
    for agent in run["agents"]:
        assert agent["usage"]["output"] > 0 and agent["usage"]["cost_usd"] > 0
        assert agent["todos"] and all(t["status"] == "completed" for t in agent["todos"])
    assert "simulated demo build" in run["agents"][-1]["handoff"]


def test_browser_demo_data_is_up_to_date():
    """The Vercel demo ships a copy of the catalog. Fix with: python backend/export_demo_data.py"""
    import json

    import export_demo_data

    assert json.loads(export_demo_data.TARGET.read_text()) == export_demo_data.data()
