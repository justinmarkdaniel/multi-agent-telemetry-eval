from __future__ import annotations

import logging
from collections.abc import Sequence

from agent_telemetry.evaluators import Evaluator
from agent_telemetry.models import EvalResult, Span, Verdict

logger = logging.getLogger(__name__)


class EvaluationRunner:
    def __init__(self, evaluators: Sequence[Evaluator]) -> None:
        self._evaluators = evaluators

    def evaluate(self, span: Span, trace: Sequence[Span]) -> list[EvalResult]:
        """Run every evaluator. One that crashes is reported as a warning, not dropped."""
        results = []
        for evaluator in self._evaluators:
            try:
                result = evaluator.evaluate(span, trace)
            except Exception:
                logger.exception("evaluator %s failed on span %s", evaluator.name, span.span_id)
                result = EvalResult(
                    evaluator=evaluator.name, verdict=Verdict.WARN, detail="evaluator error"
                )
            if result is not None:
                results.append(result)
        return results
