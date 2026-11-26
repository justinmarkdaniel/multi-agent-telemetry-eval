import pytest
from factories import span

from agent_telemetry.models import EvalResult, SpanStatus, Verdict
from agent_telemetry.store import TraceStore


def test_later_version_of_span_replaces_earlier() -> None:
    store = TraceStore()
    store.upsert("t", "run", [span("s1", status=SpanStatus.RUNNING, end_time=None)])
    store.upsert("t", "run", [span("s1", output="done")])

    trace = store.get("t")
    assert trace is not None
    assert len(trace.spans) == 1
    assert trace.spans[0].span.output == "done"


def test_only_finished_unevaluated_spans_await_evaluation() -> None:
    store = TraceStore()
    store.upsert(
        "t", "run", [span("running", status=SpanStatus.RUNNING, end_time=None), span("done")]
    )
    assert [s.span_id for s in store.spans_awaiting_evaluation("t")] == ["done"]

    store.record_evals("t", span("done"), [])
    assert store.spans_awaiting_evaluation("t") == []


def test_results_for_a_stale_span_version_are_discarded() -> None:
    store = TraceStore()
    store.upsert("t", "run", [span("s1", output="v1")])
    stale = store.spans_awaiting_evaluation("t")[0]
    store.upsert("t", "run", [span("s1", output="v2")])

    accepted = store.record_evals("t", stale, [EvalResult(evaluator="x", verdict=Verdict.PASS)])

    assert not accepted
    assert [s.span_id for s in store.spans_awaiting_evaluation("t")] == ["s1"]


def test_summary_totals() -> None:
    store = TraceStore()
    store.upsert(
        "t",
        "run",
        [
            span("a", start_time=10, end_time=12, input_tokens=5, output_tokens=5, cost_usd=0.01),
            span("b", start_time=11, end_time=15, input_tokens=20, cost_usd=0.02),
        ],
    )
    store.record_evals(
        "t",
        span("a", start_time=10, end_time=12, input_tokens=5, output_tokens=5, cost_usd=0.01),
        [EvalResult(evaluator="x", verdict=Verdict.FAIL)],
    )

    summary = store.get("t").summary  # type: ignore[union-attr]
    assert summary.total_tokens == 30
    assert summary.total_cost_usd == pytest.approx(0.03)
    assert summary.duration_seconds == 5
    assert summary.failed_evals == 1


def test_oldest_trace_is_evicted_at_capacity() -> None:
    store = TraceStore(max_traces=2)
    for trace_id in ("a", "b", "c"):
        store.upsert(trace_id, trace_id, [])
    assert [t.trace_id for t in store.recent()] == ["c", "b"]


def test_end_before_start_is_rejected() -> None:
    with pytest.raises(ValueError):
        span(start_time=10, end_time=5)
