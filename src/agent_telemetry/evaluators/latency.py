from __future__ import annotations

from collections.abc import Mapping, Sequence

from agent_telemetry.models import EvalResult, Span, SpanKind, Verdict

DEFAULT_BUDGETS_SECONDS: Mapping[SpanKind, float] = {
    SpanKind.RETRIEVAL: 1.0,
    SpanKind.TOOL: 5.0,
    SpanKind.LLM: 10.0,
    SpanKind.AGENT: 30.0,
}


class LatencyBudget:
    """Warns when a span takes longer than the budget for its kind."""

    name = "latency"

    def __init__(self, budgets: Mapping[SpanKind, float] = DEFAULT_BUDGETS_SECONDS) -> None:
        self._budgets = budgets

    def evaluate(self, span: Span, trace: Sequence[Span]) -> EvalResult | None:
        duration = span.duration_seconds
        budget = self._budgets.get(span.kind)
        if duration is None or budget is None:
            return None
        verdict = Verdict.PASS if duration <= budget else Verdict.WARN
        return EvalResult(
            evaluator=self.name,
            verdict=verdict,
            score=round(duration, 3),
            detail=f"{duration:.2f}s against a {budget:g}s budget",
        )
