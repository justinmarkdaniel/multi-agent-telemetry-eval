"""In-memory trace storage.

Bounded: once ``max_traces`` is reached the least recently updated trace is evicted. The
interface is small on purpose, so a database-backed store can replace it.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field

from agent_telemetry.models import EvalResult, Span, SpanRecord, TraceOut, TraceSummary, Verdict


@dataclass
class _Trace:
    trace_id: str
    name: str
    created_at: float
    updated_at: float
    spans: dict[str, SpanRecord] = field(default_factory=dict)


class TraceStore:
    def __init__(self, max_traces: int = 1000, clock: Callable[[], float] = time.time) -> None:
        self._traces: OrderedDict[str, _Trace] = OrderedDict()
        self._max_traces = max_traces
        self._clock = clock

    def upsert(self, trace_id: str, name: str, spans: list[Span]) -> None:
        """Create the trace if needed and replace each given span with its latest version.

        A replaced span loses its evaluations, since they were computed on old data.
        """
        now = self._clock()
        trace = self._traces.get(trace_id)
        if trace is None:
            trace = _Trace(trace_id, name, created_at=now, updated_at=now)
            self._traces[trace_id] = trace
        trace.name = name
        trace.updated_at = now
        for span in spans:
            trace.spans[span.span_id] = SpanRecord(span=span)
        self._traces.move_to_end(trace_id)
        while len(self._traces) > self._max_traces:
            self._traces.popitem(last=False)

    def get(self, trace_id: str) -> TraceOut | None:
        trace = self._traces.get(trace_id)
        return None if trace is None else _to_out(trace)

    def recent(self) -> list[TraceOut]:
        """All traces, most recently updated first."""
        return [_to_out(trace) for trace in reversed(self._traces.values())]

    def spans_awaiting_evaluation(self, trace_id: str) -> list[Span]:
        trace = self._traces.get(trace_id)
        if trace is None:
            return []
        return [
            r.span for r in trace.spans.values() if r.span.status.is_terminal and not r.evaluated
        ]

    def spans(self, trace_id: str) -> list[Span]:
        trace = self._traces.get(trace_id)
        return [] if trace is None else [r.span for r in trace.spans.values()]

    def record_evals(self, trace_id: str, span: Span, evals: list[EvalResult]) -> bool:
        """Attach results, unless the span changed while it was being evaluated."""
        trace = self._traces.get(trace_id)
        record = trace.spans.get(span.span_id) if trace else None
        if record is None or record.span != span:
            return False
        record.evals = evals
        record.evaluated = True
        return True


def _to_out(trace: _Trace) -> TraceOut:
    records = list(trace.spans.values())
    spans = [r.span for r in records]
    ends = [s.end_time for s in spans if s.end_time is not None]
    starts = [s.start_time for s in spans]
    return TraceOut(
        trace_id=trace.trace_id,
        name=trace.name,
        created_at=trace.created_at,
        updated_at=trace.updated_at,
        spans=records,
        summary=TraceSummary(
            span_count=len(spans),
            total_tokens=sum(s.input_tokens + s.output_tokens for s in spans),
            total_cost_usd=round(sum(s.cost_usd for s in spans), 6),
            duration_seconds=(max(ends) - min(starts)) if ends else None,
            failed_evals=sum(e.verdict is Verdict.FAIL for r in records for e in r.evals),
        ),
    )
