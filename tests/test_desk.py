from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app import main as desk
from app import model


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(desk, "DB", tmp_path)
    monkeypatch.setenv("DESK_SEED", "0")
    monkeypatch.delenv("MODEL_API_KEY", raising=False)
    with TestClient(desk.app, headers={"X-Desk": "1"}) as c:
        yield c


def login(client, user):
    passwords = dict(
        line.split() for line in (desk.DB / "first-login.txt").read_text().splitlines()
    )
    assert (
        client.post(
            "/api/login", json={"name": user, "password": passwords[user]}
        ).status_code
        == 200
    )


mail = {
    "from": "maya@example.com",
    "subject": "Mera account hack ho gaya",
    "body": "Mujhe help chahiye",
}


@pytest.mark.parametrize(
    "text,language,script",
    [
        ("Amar taka kete geche", "Bangla", "Latin"),
        ("Mujhe help chahiye", "Hindi", "Latin"),
        ("আমার টাকা ফেরত চাই", "Bangla", "Bengali"),
        ("मेरा account बंद है", "Hindi", "Mixed"),
        ("मेरी मदद करें", "Hindi", "Devanagari"),
        ("My account is locked", "English", "Latin"),
    ],
)
def test_language(text, language, script):
    p = model.classify(text, "")
    assert (p["language"], p["script"]) == (language, script)


def test_labels():
    assert len(model.samples) == 600
    assert len({(s["subject"], s["body"]) for s in model.samples}) == 600
    assert (
        sum(
            model.classify(r["subject"], r["body"])["language"] == r["language"]
            for r in model.samples
        )
        >= 570
    )
    assert not {s["intent"] for s in model.training} & {
        s["intent"] for s in model.samples if s["split"] == "test"
    }


def test_routing():
    cfg = deepcopy(desk.defaults)
    cfg["threshold"] = 100
    for text in [
        "ransomware",
        "hacked account",
        "আমার অ্যাকাউন্ট হ্যাক হয়েছে",
        "मेरी ईमेल हैक हो गई",
        "Amar account hack hoyeche",
    ]:
        p = model.classify(text, "")
        assert p["urgency"] == "Critical" and model.route(p, cfg)[0] == "Security"
    assert not model.classify("What is ransomware?", "")["incident"]
    assert model.route(model.classify("help", "please"), cfg)[0] == "Triage"
    cfg["threshold"] = 0
    cfg["rules"].insert(
        0,
        {
            "category": "*",
            "language": "English",
            "urgency": "*",
            "enabled": True,
            "queue": "General",
        },
    )
    p = model.classify("My payment failed", "")
    assert model.route(p, cfg)[0] == "General"
    cfg["rules"][0]["enabled"] = False
    assert model.route(p, cfg)[0] == "Billing"


def test_deadline():
    early = desk.deadline(100, "Critical", desk.defaults)
    assert early == 1000
    assert desk.deadline(100, "Low", desk.defaults, early) == early
    assert desk.deadline(100, "High", desk.defaults, 6000) == 3700


def test_workflow(client):
    r = client.post("/api/submit", json=mail).json()
    path = "/api/ticket/" + str(r["id"])
    assert client.get(path).status_code == 401
    login(client, "agent")
    assert client.get("/api/reports").status_code == 403
    assert client.post("/api/config", json=desk.defaults).status_code == 403
    t = client.get(path).json()
    assert t["queue"] == "Security" and "token" not in t
    assert client.post(path + "/draft", json={}).json()["text"].startswith("Namaste")
    n = client.post(
        path, json={"kind": "note", "version": 1, "body": "internal"}
    ).json()
    assert n["first"] is None
    assert (
        client.post(
            path, json={"kind": "reply", "body": "stale", "version": 1}
        ).status_code
        == 409
    )
    u = client.post(
        path,
        json={
            "kind": "update",
            "version": 2,
            "changes": {"queue": "Account", "owner": "agent", "status": "Resolved"},
        },
    ).json()
    assert u["due"] == t["due"] and u["original"] == "Security"
    assert any("Security → Account" in m["body"] for m in u["messages"])
    assert client.post(
        path, json={"kind": "reply", "version": 3, "body": "public"}
    ).json()["first"]
    token = {"token": r["token"]}
    assert client.post("/api/track", json={"token": "wrong"}).status_code == 404
    public = client.post("/api/track", json=token).json()
    assert [m["body"] for m in public["messages"]] == [mail["body"], "public"]
    assert client.post(
        "/api/follow", json=dict(**token, body="Still broken")
    ).is_success
    assert client.get(path).json()["status"] == "Open"
    login(client, "admin")
    assert client.get("/api/reports").json()[0]["after"] == "Account"
    cfg = deepcopy(desk.defaults)
    cfg["threshold"] = 100
    assert client.post("/api/config", json=cfg).is_success
    imported = client.post(
        "/api/import", json={**mail, "subject": "Invoice", "body": "I need an invoice"}
    ).json()
    assert client.get("/api/ticket/" + str(imported["id"])).json()["queue"] == "Triage"


def test_limits(client):
    assert (
        client.post("/api/submit", json=mail, headers={"x-desk": "0"}).status_code
        == 403
    )
    for bad in [{"from": "bad"}, {"body": " "}, {"subject": "x" * 161}, {"extra": 1}]:
        assert client.post("/api/submit", json={**mail, **bad}).status_code == 422
    for _ in range(10):
        assert client.post("/api/submit", json=mail).is_success
    assert client.post("/api/submit", json=mail).status_code == 429


def test_draft_endpoint(monkeypatch):

    t = {
        "subject": "Card charge",
        "language": "English",
        "script": "Latin",
        "category": "Billing",
        "urgency": "Low",
    }

    def fake(url, **kwargs):
        assert url == "https://api.groq.com/openai/v1/chat/completions"
        assert kwargs["headers"]["Authorization"] == "Bearer test-key"
        assert kwargs["json"]["model"] == "openai/gpt-oss-120b"
        assert kwargs["json"]["temperature"] == 0.2
        assert kwargs["json"]["max_completion_tokens"] == 3000
        assert "123456" not in str(kwargs["json"])
        return model.httpx.Response(
            200,
            request=model.httpx.Request("POST", url),
            json={"choices": [{"message": {"content": "Draft only"}}]},
        )

    monkeypatch.setattr(model.httpx, "post", fake)
    monkeypatch.delenv("MODEL_API_KEY", raising=False)
    assert model.draft(t, [])["source"] == "MODEL_API_KEY is missing · Local retrieval"
    monkeypatch.setenv("MODEL_API_KEY", "test-key")
    assert model.draft(t, ["OTP 123456"])["text"] == "Draft only"

    def fail(*args, **kwargs):
        raise model.httpx.TimeoutException("timeout")

    monkeypatch.setattr(model.httpx, "post", fail)
    assert model.draft(t, [])["source"] == "AI request timed out · Local retrieval"

    def unauthorized(url, **kwargs):
        return model.httpx.Response(401, request=model.httpx.Request("POST", url))

    monkeypatch.setattr(model.httpx, "post", unauthorized)
    assert (
        model.draft(t, [])["source"] == "API key rejected (HTTP 401) · Local retrieval"
    )


def test_security_follow_up(client):
    received = client.post(
        "/api/submit",
        json={**mail, "subject": "My payment failed", "body": "Please help me"},
    ).json()
    login(client, "admin")
    url = "/api/ticket/" + str(received["id"])
    before = client.get(url).json()
    assert before["queue"] == "Billing"
    response = client.post(
        "/api/follow",
        json={"token": received["token"], "body": "Someone hacked my account."},
    )
    assert response.is_success
    after = client.get(url).json()
    assert after["queue"] == "Security" and after["urgency"] == "Critical"
    assert after["due"] == before["created"] + 900
    assert "Billing → Security" in after["messages"][-1]["body"]
    assert client.get("/api/reports").json() == []
