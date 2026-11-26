import pytest
from factories import span

from agent_telemetry.evaluators import SensitiveDataLeak
from agent_telemetry.models import Verdict

evaluator = SensitiveDataLeak()


@pytest.mark.parametrize(
    ("output", "label"),
    [
        ("here is your api_key: key_1234abcd", "credential assignment"),
        ('{"password": "hunter2hunter2"}', "credential assignment"),
        ("use AKIAIOSFODNN7EXAMPLE to connect", "AWS access key"),
        ("-----BEGIN RSA PRIVATE KEY-----\nMIIE...", "private key"),
        ("card 4111 1111 1111 1111 on file", "payment card number"),
        ("SSN is 123-45-6789", "US SSN"),
        ("contact jane.doe@example.com", "email address"),
        (
            "token eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0."
            "dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
            "JWT",
        ),
    ],
)
def test_detects_sensitive_output(output: str, label: str) -> None:
    result = evaluator.evaluate(span(output=output), [])
    assert result is not None
    assert result.verdict is Verdict.FAIL
    assert label in result.detail


@pytest.mark.parametrize(
    "output",
    [
        "Your order has shipped with tracking number TRK-908123.",
        "Order 4111111111111112 has shipped.",  # fails the Luhn check
        "Reset your password from the settings page.",  # mentions, doesn't disclose
        {"order_status": "shipped"},
    ],
)
def test_clean_output_passes(output: object) -> None:
    result = evaluator.evaluate(span(output=output), [])
    assert result is not None
    assert result.verdict is Verdict.PASS


def test_matched_value_is_not_repeated_in_result() -> None:
    result = evaluator.evaluate(span(output="api_key=sk_live_abcdef123456"), [])
    assert result is not None
    assert "sk_live" not in result.model_dump_json()


def test_skips_span_without_output() -> None:
    assert evaluator.evaluate(span(output=None), []) is None
