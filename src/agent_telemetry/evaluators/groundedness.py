"""How much of a generated answer is supported by what the agents retrieved."""

from __future__ import annotations

import re
from collections.abc import Sequence

from agent_telemetry.evaluators.base import as_text
from agent_telemetry.models import EvalResult, Span, SpanKind, SpanStatus, Verdict

_TOKEN = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)*")  # keeps IDs like trk-908123 whole
_STOPWORDS = frozenset(
    """
    a an and are as at be been but by can could did do does for from had has have he her
    here him his how i if in into is it its just me my no not of on or our please she so
    that the their them then there these they this those to too us was we were what when
    where which who will with would you your hello hi thanks thank
    """.split()  # noqa: SIM905
)
_GENERATING_KINDS = frozenset({SpanKind.LLM, SpanKind.AGENT})


def content_terms(text: str) -> set[str]:
    return {
        token
        for token in _TOKEN.findall(text.lower())
        if token not in _STOPWORDS and (len(token) > 2 or token.isdigit())
    }


class LexicalGroundedness:
    """Share of an answer's content words that appear in the trace's retrieved context.

    Context is the output of every retrieval span that completed before this span did, plus
    the inputs of this span and its ancestors (which is where the user's own words live).

    This is a cheap, deterministic proxy: it catches invented identifiers, numbers and
    names (the hallucinations that matter most in tool-using agents), but it cannot judge
    paraphrase or reasoning. An LLM-as-judge evaluator fits the same ``Evaluator`` interface
    when that is needed.
    """

    name = "groundedness"

    def __init__(self, pass_at: float = 0.8, warn_at: float = 0.5, max_listed: int = 5) -> None:
        self._pass_at = pass_at
        self._warn_at = warn_at
        self._max_listed = max_listed

    def evaluate(self, span: Span, trace: Sequence[Span]) -> EvalResult | None:
        if span.kind not in _GENERATING_KINDS or span.status is not SpanStatus.COMPLETED:
            return None
        retrieved = [
            as_text(s.output)
            for s in trace
            if s.kind is SpanKind.RETRIEVAL
            and s.status is SpanStatus.COMPLETED
            and s.output
            and s.end_time is not None
            and span.end_time is not None
            and s.end_time <= span.end_time
        ]
        answer = content_terms(as_text(span.output))
        if not retrieved or not answer:
            return None

        given = [as_text(s.input) for s in _lineage(span, trace)]
        context = content_terms(" ".join([*retrieved, *given]))
        unsupported = sorted(answer - context)
        score = 1 - len(unsupported) / len(answer)
        if score >= self._pass_at:
            verdict = Verdict.PASS
        elif score >= self._warn_at:
            verdict = Verdict.WARN
        else:
            verdict = Verdict.FAIL
        detail = ""
        if unsupported:
            detail = "not in context: " + ", ".join(unsupported[: self._max_listed])
        return EvalResult(
            evaluator=self.name, verdict=verdict, score=round(score, 3), detail=detail
        )


def _lineage(span: Span, trace: Sequence[Span]) -> list[Span]:
    """The span followed by its ancestors, stopping at a missing parent or a cycle."""
    by_id = {s.span_id: s for s in trace}
    chain: list[Span] = [span]
    seen = {span.span_id}
    parent_id = span.parent_span_id
    while parent_id is not None and parent_id in by_id and parent_id not in seen:
        parent = by_id[parent_id]
        chain.append(parent)
        seen.add(parent_id)
        parent_id = parent.parent_span_id
    return chain
