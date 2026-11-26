"""Online evaluators. Each one inspects a finished span and returns a result, or ``None``
when it does not apply to that span."""

from __future__ import annotations

from agent_telemetry.evaluators.base import Evaluator
from agent_telemetry.evaluators.groundedness import LexicalGroundedness
from agent_telemetry.evaluators.latency import LatencyBudget
from agent_telemetry.evaluators.sensitive_data import SensitiveDataLeak

__all__ = ["Evaluator", "LatencyBudget", "LexicalGroundedness", "SensitiveDataLeak", "default"]


def default() -> list[Evaluator]:
    return [SensitiveDataLeak(), LexicalGroundedness(), LatencyBudget()]
