"""HTTP + WebSocket API and the dashboard.

Concurrency model: all store access happens on the event loop, and store methods never
await, so no lock is needed. Evaluators are synchronous and may be slow (an LLM judge
would be), so they run in a worker thread on immutable span snapshots, and their results
are written back on the loop.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from agent_telemetry import evaluators as default_evaluators
from agent_telemetry.broadcaster import Broadcaster
from agent_telemetry.evaluation import EvaluationRunner
from agent_telemetry.evaluators import Evaluator
from agent_telemetry.models import TraceIn, TraceOut
from agent_telemetry.store import TraceStore

STATIC_DIR = Path(__file__).parent / "static"


def create_app(
    store: TraceStore | None = None, evaluators: Sequence[Evaluator] | None = None
) -> FastAPI:
    store = store or TraceStore()
    runner = EvaluationRunner(default_evaluators.default() if evaluators is None else evaluators)
    broadcaster = Broadcaster()
    app = FastAPI(title="Agent telemetry")

    async def publish(trace_id: str) -> None:
        trace = store.get(trace_id)
        if trace is not None:
            await broadcaster.send({"type": "trace", "data": trace.model_dump(mode="json")})

    async def evaluate(trace_id: str) -> None:
        pending = store.spans_awaiting_evaluation(trace_id)
        if not pending:
            return
        context = store.spans(trace_id)
        results = await asyncio.to_thread(
            lambda: [(span, runner.evaluate(span, context)) for span in pending]
        )
        recorded = [store.record_evals(trace_id, span, evals) for span, evals in results]
        if any(recorded):
            await publish(trace_id)

    @app.post("/api/traces", status_code=202)
    async def ingest(trace: TraceIn, background: BackgroundTasks) -> dict[str, str]:
        """Create a trace or update spans in it. Evaluation happens after the response."""
        store.upsert(trace.trace_id, trace.name, trace.spans)
        await publish(trace.trace_id)
        background.add_task(evaluate, trace.trace_id)
        return {"trace_id": trace.trace_id}

    @app.get("/api/traces")
    async def list_traces() -> list[TraceOut]:
        return store.recent()

    @app.get("/api/traces/{trace_id}")
    async def get_trace(trace_id: str) -> TraceOut:
        trace = store.get(trace_id)
        if trace is None:
            raise HTTPException(404, "trace not found")
        return trace

    @app.websocket("/ws")
    async def live(websocket: WebSocket) -> None:
        await websocket.accept()
        broadcaster.add(websocket)
        try:
            snapshot = [t.model_dump(mode="json") for t in store.recent()]
            await websocket.send_json({"type": "snapshot", "data": snapshot})
            while True:
                await websocket.receive_text()  # keeps the connection open; clients send nothing
        except WebSocketDisconnect:
            pass
        finally:
            broadcaster.remove(websocket)

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="dashboard")
    return app
