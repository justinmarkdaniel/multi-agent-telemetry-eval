from __future__ import annotations

from typing import Any

from agent_telemetry.models import Span, SpanKind, SpanStatus


def span(span_id: str = "s1", **overrides: Any) -> Span:
    fields: dict[str, Any] = {
        "span_id": span_id,
        "name": f"span {span_id}",
        "kind": SpanKind.LLM,
        "status": SpanStatus.COMPLETED,
        "start_time": 100.0,
        "end_time": 101.0,
    }
    fields.update(overrides)
    return Span(**fields)
