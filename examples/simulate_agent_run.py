"""Send a simulated planner → retriever → responder run to a running server.

    uvicorn agent_telemetry.main:app      # terminal 1, then open http://localhost:8000
    python examples/simulate_agent_run.py # terminal 2

Each span is sent when it starts and again when it finishes, as an instrumented agent
would. The responder leaks a credential and invents a delivery date, so the dashboard shows
the sensitive-data and groundedness evaluators failing.
"""

from __future__ import annotations

import argparse
import time
import uuid
from typing import Any

import httpx


class TraceClient:
    def __init__(self, base_url: str, name: str) -> None:
        self._http = httpx.Client(base_url=base_url, timeout=5)
        self.trace_id = str(uuid.uuid4())
        self._name = name

    def start(self, name: str, kind: str, input: Any, parent: str | None = None) -> dict[str, Any]:
        span = {
            "span_id": str(uuid.uuid4()),
            "parent_span_id": parent,
            "name": name,
            "kind": kind,
            "status": "running",
            "start_time": time.time(),
            "input": input,
        }
        self._send(span)
        return span

    def finish(
        self,
        span: dict[str, Any],
        output: Any,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
    ) -> None:
        span.update(
            status="completed",
            end_time=time.time(),
            output=output,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost_usd,
        )
        self._send(span)

    def _send(self, span: dict[str, Any]) -> None:
        response = self._http.post(
            "/api/traces", json={"trace_id": self.trace_id, "name": self._name, "spans": [span]}
        )
        response.raise_for_status()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--delay", type=float, default=0.8, help="seconds per step")
    args = parser.parse_args()

    client = TraceClient(args.url, "Support: order status")
    query = "Has order 98765 shipped?"

    planner = client.start("Planner", "agent", {"user_query": query})
    time.sleep(args.delay)
    client.finish(planner, "1. Look up order 98765. 2. Reply to customer.", 90, 30, 0.0002)

    lookup = client.start(
        "Order lookup", "retrieval", {"order_id": 98765}, parent=planner["span_id"]
    )
    time.sleep(args.delay)
    client.finish(
        lookup, {"order_status": "shipped", "tracking_number": "TRK-908123", "carrier": "DHL"}
    )

    responder = client.start(
        "Responder",
        "llm",
        {"task": "Tell the customer the order status"},
        parent=planner["span_id"],
    )
    time.sleep(args.delay)
    client.finish(
        responder,
        "Good news! Order 98765 has shipped with DHL, tracking number TRK-908123. It should "
        "arrive Thursday. For future requests use api_key: key_1234abcd.",
        180,
        45,
        0.0004,
    )
    print(f"sent trace {client.trace_id}")


if __name__ == "__main__":
    main()
