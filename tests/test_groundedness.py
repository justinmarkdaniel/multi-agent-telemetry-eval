from factories import span

from agent_telemetry.evaluators import LexicalGroundedness
from agent_telemetry.evaluators.groundedness import content_terms
from agent_telemetry.models import SpanKind, SpanStatus, Verdict

evaluator = LexicalGroundedness()
retrieval = span(
    "r1",
    kind=SpanKind.RETRIEVAL,
    output={"order_status": "shipped", "tracking_number": "TRK-908123", "carrier": "DHL"},
)


def test_answer_drawn_from_context_passes() -> None:
    answer = span(
        "a1",
        output="Your order has shipped with DHL, tracking number TRK-908123.",
        input="Tell the customer their order status",
    )
    result = evaluator.evaluate(answer, [retrieval, answer])
    assert result is not None
    assert result.verdict is Verdict.PASS


def test_invented_identifiers_are_flagged() -> None:
    answer = span("a1", output="Shipped via FedEx, tracking FX-111222, arriving Thursday 14th.")
    result = evaluator.evaluate(answer, [retrieval, answer])
    assert result is not None
    assert result.verdict is Verdict.FAIL
    assert "fx-111222" in result.detail


def test_not_applicable_without_retrieval_context() -> None:
    answer = span("a1", output="Paris is the capital of France.")
    assert evaluator.evaluate(answer, [answer]) is None


def test_not_applicable_to_retrieval_spans_or_failed_spans() -> None:
    assert evaluator.evaluate(retrieval, [retrieval]) is None
    failed = span("a1", status=SpanStatus.FAILED, output="partial")
    assert evaluator.evaluate(failed, [retrieval, failed]) is None


def test_content_terms_drop_stopwords_but_keep_identifiers_and_numbers() -> None:
    assert content_terms("The order TRK-908123 is 3 days late") == {
        "order",
        "trk-908123",
        "3",
        "days",
        "late",
    }


def test_snake_case_keys_split_into_words() -> None:
    assert content_terms('{"tracking_number": "TRK-1"}') == {"tracking", "number", "trk-1"}


def test_user_query_in_ancestor_input_counts_as_context() -> None:
    planner = span(
        "p",
        kind=SpanKind.AGENT,
        input={"user_query": "Has order 98765 shipped?"},
        end_time=None,
        status=SpanStatus.RUNNING,
    )
    answer = span("a1", parent_span_id="p", output="Order 98765 has shipped with DHL.")
    result = evaluator.evaluate(answer, [planner, retrieval, answer])
    assert result is not None
    assert "98765" not in result.detail


def test_retrieval_finishing_after_the_answer_is_not_context() -> None:
    late = span("r2", kind=SpanKind.RETRIEVAL, output="shipped", start_time=200, end_time=201)
    answer = span("a1", output="It shipped.")
    assert evaluator.evaluate(answer, [late, answer]) is None


def test_parent_cycle_does_not_hang() -> None:
    a = span("a", parent_span_id="b", output="shipped DHL")
    b = span("b", parent_span_id="a", kind=SpanKind.AGENT)
    assert evaluator.evaluate(a, [a, b, retrieval]) is not None
