from fastapi.testclient import TestClient

from studygraph.api import app

client = TestClient(app)


def test_health():
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["provider"] == "template" and body["chunks"] > 0


def test_session_round_trip():
    started = client.post("/sessions", json={"goal": "variance and standard deviation"}).json()
    assert started["status"] == "awaiting_review" and started["questions"]
    sid = started["session_id"]
    assert client.get(f"/sessions/{sid}").json()["session_id"] == sid
    done = client.post(f"/sessions/{sid}/review", json={"approved": True}).json()
    assert done["status"] == "published"
    assert client.post(f"/sessions/{sid}/review", json={"approved": True}).status_code == 409


def test_errors():
    assert client.get("/sessions/nope").status_code == 404
    assert client.post("/sessions/nope/review", json={"approved": True}).status_code == 404
    assert client.post("/sessions", json={"goal": ""}).status_code == 422
