from typing import Any

import pytest
from fastapi.testclient import TestClient

from agent_telemetry.app import create_app


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def payload(**span_fields: Any) -> dict[str, Any]:
    span = {"span_id": "s1", "name": "responder", "kind": "llm", "start_time": 1.0}
    span.update(span_fields)
    return {"trace_id": "t1", "name": "support run", "spans": [span]}


def test_ingest_then_read_back(client: TestClient) -> None:
    assert client.post("/api/traces", json=payload()).status_code == 202
    trace = client.get("/api/traces/t1").json()
    assert trace["spans"][0]["span"]["name"] == "responder"
    assert trace["spans"][0]["evaluated"] is False  # still running


def test_completed_span_is_evaluated(client: TestClient) -> None:
    client.post(
        "/api/traces", json=payload(status="completed", end_time=2.0, output="api_key=abc12345")
    )
    evals = {
        e["evaluator"]: e["verdict"]
        for e in client.get("/api/traces/t1").json()["spans"][0]["evals"]
    }
    assert evals["sensitive_data"] == "fail"


def test_websocket_receives_snapshot_update_and_evaluation(client: TestClient) -> None:
    with client.websocket_connect("/ws") as ws:
        assert ws.receive_json() == {"type": "snapshot", "data": []}

        client.post("/api/traces", json=payload(status="completed", end_time=2.0, output="ok"))

        ingested = ws.receive_json()
        assert ingested["data"]["spans"][0]["evaluated"] is False
        evaluated = ws.receive_json()
        assert evaluated["data"]["spans"][0]["evaluated"] is True


def test_unknown_trace_is_404(client: TestClient) -> None:
    assert client.get("/api/traces/nope").status_code == 404


def test_invalid_span_is_422(client: TestClient) -> None:
    assert client.post("/api/traces", json=payload(status="exploded")).status_code == 422


def test_dashboard_is_served(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "app.js" in response.text
