"""Trace and span schema.

A trace is one end-to-end run (for example one user request). Spans are the steps inside it,
linked by ``parent_span_id`` into a tree. Clients send spans as they start and again when
they finish; the latest version of a span replaces the earlier one.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator


class SpanStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"

    @property
    def is_terminal(self) -> bool:
        return self is not SpanStatus.RUNNING


class SpanKind(StrEnum):
    AGENT = "agent"
    LLM = "llm"
    RETRIEVAL = "retrieval"
    TOOL = "tool"


class Verdict(StrEnum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"


class EvalResult(BaseModel):
    evaluator: str
    verdict: Verdict
    score: float | None = None
    detail: str = ""


class Span(BaseModel):
    span_id: str = Field(min_length=1, max_length=128)
    parent_span_id: str | None = None
    name: str = Field(min_length=1, max_length=256)
    kind: SpanKind = SpanKind.AGENT
    status: SpanStatus = SpanStatus.RUNNING
    start_time: float
    end_time: float | None = None
    input: Any = None
    output: Any = None
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)
    error: str | None = None

    @model_validator(mode="after")
    def _end_after_start(self) -> Span:
        if self.end_time is not None and self.end_time < self.start_time:
            raise ValueError("end_time is before start_time")
        return self

    @property
    def duration_seconds(self) -> float | None:
        return None if self.end_time is None else self.end_time - self.start_time


class SpanRecord(BaseModel):
    """A span as stored: the client's data plus the evaluations run against it."""

    span: Span
    evaluated: bool = False
    evals: list[EvalResult] = Field(default_factory=list)


class TraceIn(BaseModel):
    trace_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=256)
    spans: list[Span] = Field(default_factory=list, max_length=1000)


class TraceSummary(BaseModel):
    span_count: int
    total_tokens: int
    total_cost_usd: float
    duration_seconds: float | None
    failed_evals: int


class TraceOut(BaseModel):
    trace_id: str
    name: str
    created_at: float
    updated_at: float
    spans: list[SpanRecord]
    summary: TraceSummary
