from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any, Protocol

from agent_telemetry.models import EvalResult, Span


class Evaluator(Protocol):
    name: str

    def evaluate(self, span: Span, trace: Sequence[Span]) -> EvalResult | None:
        """Judge ``span``; ``trace`` holds every span in the same trace for context."""
        ...


def as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str)
