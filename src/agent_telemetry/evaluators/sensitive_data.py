"""Flags span outputs that contain credentials or personal data."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from agent_telemetry.evaluators.base import as_text
from agent_telemetry.models import EvalResult, Span, Verdict


def _passes_luhn(candidate: str) -> bool:
    digits = [int(c) for c in candidate if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    checksum = 0
    for position, digit in enumerate(reversed(digits)):
        if position % 2 == 1:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        checksum += digit
    return checksum % 10 == 0


@dataclass(frozen=True)
class Detector:
    label: str
    pattern: re.Pattern[str]
    confirm: Callable[[str], bool] = lambda _match: True


DETECTORS: tuple[Detector, ...] = (
    Detector("private key", re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----")),
    Detector("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    Detector("JWT", re.compile(r"\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,}")),
    Detector(
        "credential assignment",
        re.compile(
            r"(?i)\b(?:api[_ -]?key|secret|access[_ -]?token|password)\b"  # the name,
            r"[\"']?\s*[:=]\s*[\"']?[^\s\"']{6,}"  # then an assigned value of 6+ characters
        ),
    ),
    Detector("payment card number", re.compile(r"\b\d(?:[ -]?\d){12,18}\b"), _passes_luhn),
    Detector("US SSN", re.compile(r"\b(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b")),
    Detector("email address", re.compile(r"\b[\w.%+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b")),
)


class SensitiveDataLeak:
    """Regex detectors over the span's output.

    Matched values are never echoed back. The result names only what kind of data was found,
    so the dashboard does not become a second copy of the leak. Expect false negatives on
    free-form PII such as names and addresses; that needs an NER model.
    """

    name = "sensitive_data"

    def __init__(self, detectors: Sequence[Detector] = DETECTORS) -> None:
        self._detectors = detectors

    def evaluate(self, span: Span, trace: Sequence[Span]) -> EvalResult | None:
        text = as_text(span.output)
        if not text:
            return None
        found = [d.label for d in self._detectors if self._matches(d, text)]
        if found:
            return EvalResult(evaluator=self.name, verdict=Verdict.FAIL, detail=", ".join(found))
        return EvalResult(evaluator=self.name, verdict=Verdict.PASS)

    @staticmethod
    def _matches(detector: Detector, text: str) -> bool:
        return any(detector.confirm(m.group()) for m in detector.pattern.finditer(text))
