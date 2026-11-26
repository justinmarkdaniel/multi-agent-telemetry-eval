# Multi-agent telemetry & online evaluation

Tracing and live evaluation for multi-agent LLM systems. Agents report spans (planner,
retriever, tool call, LLM call) as they start and finish. The server assembles them into a
tree, runs evaluators on each finished span in the background, and streams everything to a
dashboard over a WebSocket.

![Dashboard](docs/dashboard.png)

## What it does

- **Span trees.** Spans link by `parent_span_id` and render as a nested tree. A span is sent
  again when it finishes, and the latest version replaces the old one (and its stale
  evaluations).
- **Online evaluation, off the request path.** Ingest returns `202` immediately. Evaluators
  run afterwards in a worker thread, so a slow evaluator (an LLM judge, say) never blocks
  ingestion or the event loop. Results computed against a span that changed mid-evaluation
  are discarded.
- **Live dashboard.** A snapshot on connect, then a push on every update and every finished
  evaluation, with automatic reconnect. Links like `/#<trace_id>` deep-link to a trace.

### Evaluators

| Evaluator | Applies to | Checks |
|---|---|---|
| `sensitive_data` | any span with output | private keys, AWS keys, JWTs, `api_key=…`-style credentials, Luhn-valid card numbers, SSNs, emails. Reports *what kind* was found and never echoes the value |
| `groundedness` | LLM / agent spans in a trace with retrieval | share of the answer's content words found in retrieved context plus the user's input. Lists the unsupported terms |
| `latency` | any finished span | duration against a per-kind budget (retrieval 1 s, tool 5 s, LLM 10 s, agent 30 s) |

These are deliberately cheap and deterministic, so they can run on every span. The
groundedness check is lexical. It is good at catching invented identifiers, numbers and
names, which are the costly hallucinations in tool-using agents, but it cannot judge
paraphrase. Anything implementing the `Evaluator` protocol plugs in, including an
LLM-as-judge:

```python
class Evaluator(Protocol):
    name: str

    def evaluate(self, span: Span, trace: Sequence[Span]) -> EvalResult | None: ...


app = create_app(evaluators=[*evaluators.default(), MyJudge()])
```

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

uvicorn agent_telemetry.main:app           # then open http://localhost:8000
python examples/simulate_agent_run.py      # in another terminal
```

The simulation sends a planner → order lookup → responder run. The responder leaks a
credential and invents a delivery day, so `sensitive_data` and `groundedness` fail on that
span.

## API

`POST /api/traces`: create a trace or upsert spans into it.

```json
{
  "trace_id": "8f0c…",
  "name": "Support: order status",
  "spans": [{
    "span_id": "a1", "parent_span_id": "p1", "name": "Responder", "kind": "llm",
    "status": "completed", "start_time": 1732600000.1, "end_time": 1732600001.4,
    "input": {"task": "…"}, "output": "…",
    "input_tokens": 180, "output_tokens": 45, "cost_usd": 0.0004
  }]
}
```

`GET /api/traces` lists traces (most recent first), `GET /api/traces/{id}` returns one
trace, and `WS /ws` streams snapshots and updates.

## Design

```
src/agent_telemetry/
  models.py        pydantic schema: Span, SpanRecord, TraceOut, EvalResult
  store.py         bounded in-memory store (LRU eviction), summaries
  evaluators/      one module per evaluator + the Evaluator protocol
  evaluation.py    runs evaluators; a crashing evaluator becomes a warning, not a lost span
  broadcaster.py   WebSocket fan-out, dropping dead clients
  app.py           FastAPI app factory: routes, background evaluation, static dashboard
  static/          dashboard (vanilla JS; trace data is only ever inserted as text)
```

All store access happens on the event loop, and store methods never await, so the store
needs no lock. Only the evaluators leave the loop, and they work on immutable span
snapshots.

**Limits.** Storage is in memory and capped at 1,000 traces, so swap `TraceStore` for a
database to persist. There is no authentication, so run it on a trusted network or behind
an auth proxy. Span format is this project's own. Mapping OpenTelemetry GenAI spans onto it
is a natural next step.

## Tests

```bash
pytest
ruff check . && mypy
```

Covers each detector (and its false-positive guards), groundedness scoring and its context
rules, stale-evaluation handling, summaries and eviction, and the API end to end, including
an evaluation result arriving over the WebSocket.
