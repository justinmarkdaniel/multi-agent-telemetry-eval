from collections.abc import Sequence

from factories import span

from agent_telemetry.evaluation import EvaluationRunner
from agent_telemetry.evaluators import LatencyBudget
from agent_telemetry.models import EvalResult, Span, SpanKind, Verdict


def test_latency_within_budget_passes() -> None:
    result = LatencyBudget().evaluate(span(kind=SpanKind.RETRIEVAL, end_time=100.5), [])
    assert result is not None
    assert result.verdict is Verdict.PASS


def test_latency_over_budget_warns() -> None:
    result = LatencyBudget({SpanKind.LLM: 2.0}).evaluate(span(end_time=103.0), [])
    assert result is not None
    assert result.verdict is Verdict.WARN
    assert result.score == 3.0


def test_latency_skips_unfinished_span() -> None:
    assert LatencyBudget().evaluate(span(end_time=None), []) is None


class Exploding:
    name = "exploding"

    def evaluate(self, span: Span, trace: Sequence[Span]) -> EvalResult | None:
        raise RuntimeError("boom")


def test_crashing_evaluator_is_reported_not_fatal() -> None:
    results = EvaluationRunner([Exploding(), LatencyBudget()]).evaluate(span(), [])
    assert [(r.evaluator, r.verdict) for r in results] == [
        ("exploding", Verdict.WARN),
        ("latency", Verdict.PASS),
    ]
