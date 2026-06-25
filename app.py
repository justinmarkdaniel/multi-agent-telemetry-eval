import json
import asyncio
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, BackgroundTasks, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import time
import uuid

app = FastAPI(title="Enterprise Multi-Agent Telemetry & Eval Platform")

# In-memory storage for traces and active websocket connections
traces: Dict[str, Dict[str, Any]] = {}
active_connections: List[WebSocket] = []

class Span(BaseModel):
    span_id: str
    parent_span_id: Optional[str] = None
    name: str
    start_time: float
    end_time: Optional[float] = None
    input_data: Any
    output_data: Optional[Any] = None
    tokens_used: Optional[int] = 0
    estimated_cost: Optional[float] = 0.0
    status: str = "running" # running, completed, failed
    eval_results: Optional[Dict[str, Any]] = {}

class Trace(BaseModel):
    trace_id: str
    name: str
    spans: List[Span] = []
    created_at: float

async def broadcast_trace(trace_id: str):
    """Send trace updates to all active websocket connections."""
    if trace_id not in traces:
        return
    payload = {
        "type": "trace_update",
        "data": traces[trace_id]
    }
    dead_connections = []
    for connection in active_connections:
        try:
            await connection.send_text(json.dumps(payload))
        except Exception:
            dead_connections.append(connection)
    for conn in dead_connections:
        if conn in active_connections:
            active_connections.remove(conn)

def run_evaluations(trace_id: str):
    """Background task to run evaluations on completed spans."""
    time.sleep(0.5) # Simulate processing delay
    if trace_id not in traces:
        return
    
    trace = traces[trace_id]
    for span in trace["spans"]:
        if span["status"] == "completed" and not span["eval_results"]:
            # Perform custom evaluations
            eval_results = {}
            
            # 1. Regex Guardrail: PII detection
            output_str = str(span.get("output_data") or "")
            input_str = str(span.get("input_data") or "")
            pii_found = any(x in output_str.lower() for x in ["password", "secret_key", "ssn", "api_key"])
            eval_results["guardrails"] = {
                "passed": not pii_found,
                "reason": "PII leak detected (e.g. password, API key)" if pii_found else "No PII leaks detected"
            }

            # 2. LLM-As-A-Judge Groundedness (Simulated)
            # Check context containment (mocking semantic containment)
            groundedness_score = 1.0
            if "not found" in output_str.lower() or "sorry" in output_str.lower():
                groundedness_score = 0.6
            eval_results["groundedness"] = {
                "score": groundedness_score,
                "status": "PASS" if groundedness_score >= 0.8 else "WARN"
            }

            # 3. Latency Check
            latency = 0.0
            if span.get("end_time") and span.get("start_time"):
                latency = span["end_time"] - span["start_time"]
            eval_results["latency_check"] = {
                "latency_seconds": round(latency, 3),
                "status": "PASS" if latency < 2.0 else "SLOW"
            }
            
            span["eval_results"] = eval_results
            
    # Trigger socket broadcast after eval completes
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.run_coroutine_threadsafe(broadcast_trace(trace_id), loop)
        else:
            loop.run_until_complete(broadcast_trace(trace_id))
    except Exception:
        pass

@app.post("/api/traces")
async def receive_trace(trace: Trace, background_tasks: BackgroundTasks):
    trace_id = trace.trace_id
    if trace_id not in traces:
        traces[trace_id] = trace.dict()
    else:
        # Merge or update existing trace spans
        existing_spans = {s["span_id"]: s for s in traces[trace_id]["spans"]}
        for s in trace.spans:
            existing_spans[s.span_id] = s.dict()
        traces[trace_id]["spans"] = list(existing_spans.values())
    
    # Broadcast to active frontend connections
    await broadcast_trace(trace_id)
    
    # Trigger async background evaluations
    background_tasks.add_task(run_evaluations, trace_id)
    return {"status": "success", "trace_id": trace_id}

@app.get("/api/traces")
async def list_traces():
    return list(traces.values())

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_connections.append(websocket)
    try:
        # Send initial dump
        await websocket.send_text(json.dumps({
            "type": "init",
            "data": list(traces.values())
        }))
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        if websocket in active_connections:
            active_connections.remove(websocket)

# Serve the Single-Page Dashboard directly
DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Enterprise Multi-Agent Telemetry Dashboard</title>
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-primary: #0b0f19;
            --bg-secondary: #111827;
            --bg-tertiary: #1f2937;
            --accent: #6366f1;
            --accent-hover: #4f46e5;
            --text-primary: #f9fafb;
            --text-secondary: #9ca3af;
            --success: #10b981;
            --warning: #f59e0b;
            --error: #ef4444;
            --border: #374151;
        }

        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
            font-family: 'Plus Jakarta Sans', sans-serif;
        }

        body {
            background-color: var(--bg-primary);
            color: var(--text-primary);
            display: flex;
            height: 100vh;
            overflow: hidden;
        }

        /* Sidebar */
        .sidebar {
            width: 320px;
            background-color: var(--bg-secondary);
            border-right: 1px solid var(--border);
            display: flex;
            flex-direction: column;
            height: 100%;
        }

        .sidebar-header {
            padding: 24px;
            border-bottom: 1px solid var(--border);
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .sidebar-header h1 {
            font-size: 1.1rem;
            font-weight: 700;
            letter-spacing: -0.5px;
            background: linear-gradient(to right, #818cf8, #c084fc);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        .trace-list {
            flex: 1;
            overflow-y: auto;
            padding: 16px;
        }

        .trace-item {
            padding: 16px;
            border-radius: 12px;
            background-color: var(--bg-tertiary);
            margin-bottom: 12px;
            cursor: pointer;
            border: 1px solid transparent;
            transition: all 0.2s ease;
        }

        .trace-item:hover {
            border-color: var(--accent);
            transform: translateY(-2px);
        }

        .trace-item.active {
            border-color: var(--accent);
            background-color: rgba(99, 102, 241, 0.1);
        }

        .trace-item-title {
            font-weight: 600;
            font-size: 0.95rem;
            margin-bottom: 6px;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        .trace-item-meta {
            display: flex;
            justify-content: space-between;
            font-size: 0.75rem;
            color: var(--text-secondary);
        }

        /* Main Content */
        .main-content {
            flex: 1;
            display: flex;
            flex-direction: column;
            height: 100%;
            overflow: hidden;
        }

        .main-header {
            height: 70px;
            border-bottom: 1px solid var(--border);
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 0 32px;
            background-color: var(--bg-secondary);
        }

        .main-header h2 {
            font-size: 1.25rem;
            font-weight: 600;
        }

        .stats-grid {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 20px;
            padding: 24px 32px;
        }

        .stat-card {
            background-color: var(--bg-secondary);
            border: 1px solid var(--border);
            border-radius: 16px;
            padding: 20px;
            display: flex;
            flex-direction: column;
            gap: 8px;
            box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
        }

        .stat-card .label {
            font-size: 0.8rem;
            color: var(--text-secondary);
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }

        .stat-card .value {
            font-size: 1.75rem;
            font-weight: 700;
        }

        /* Trace Graph View */
        .trace-view-container {
            flex: 1;
            display: grid;
            grid-template-columns: 3fr 2fr;
            padding: 0 32px 32px 32px;
            gap: 24px;
            overflow: hidden;
        }

        .panel {
            background-color: var(--bg-secondary);
            border: 1px solid var(--border);
            border-radius: 16px;
            display: flex;
            flex-direction: column;
            overflow: hidden;
        }

        .panel-header {
            padding: 16px 24px;
            border-bottom: 1px solid var(--border);
            font-weight: 600;
            font-size: 0.95rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .panel-body {
            flex: 1;
            overflow-y: auto;
            padding: 24px;
        }

        /* Span Tree Visualizer */
        .span-node {
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 12px;
            background-color: var(--bg-tertiary);
            cursor: pointer;
            transition: all 0.2s ease;
        }

        .span-node:hover {
            border-color: var(--accent);
        }

        .span-node.active {
            border-color: var(--accent);
            box-shadow: 0 0 12px rgba(99, 102, 241, 0.25);
        }

        .span-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 8px;
        }

        .span-name {
            font-weight: 600;
            font-size: 0.95rem;
        }

        .span-badge {
            font-size: 0.7rem;
            padding: 4px 8px;
            border-radius: 20px;
            font-weight: 600;
            text-transform: uppercase;
        }

        .span-badge.completed { background-color: rgba(16, 185, 129, 0.1); color: var(--success); }
        .span-badge.running { background-color: rgba(245, 158, 11, 0.1); color: var(--warning); }
        .span-badge.failed { background-color: rgba(239, 68, 68, 0.1); color: var(--error); }

        .span-meta {
            display: flex;
            gap: 16px;
            font-size: 0.75rem;
            color: var(--text-secondary);
        }

        /* Span Details Panel */
        .detail-section {
            margin-bottom: 24px;
        }

        .detail-section h4 {
            font-size: 0.8rem;
            text-transform: uppercase;
            color: var(--text-secondary);
            margin-bottom: 8px;
            letter-spacing: 0.5px;
        }

        .code-box {
            background-color: var(--bg-primary);
            border: 1px solid var(--border);
            border-radius: 8px;
            padding: 12px;
            font-family: monospace;
            font-size: 0.85rem;
            white-space: pre-wrap;
            word-break: break-all;
            color: #38bdf8;
        }

        .eval-pill {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            padding: 6px 12px;
            border-radius: 8px;
            font-size: 0.8rem;
            margin-right: 8px;
            margin-bottom: 8px;
            font-weight: 500;
        }
        .eval-pill.pass { background-color: rgba(16, 185, 129, 0.1); border: 1px solid var(--success); color: var(--success); }
        .eval-pill.warn { background-color: rgba(245, 158, 11, 0.1); border: 1px solid var(--warning); color: var(--warning); }
        .eval-pill.fail { background-color: rgba(239, 68, 68, 0.1); border: 1px solid var(--error); color: var(--error); }
    </style>
</head>
<body>
    <div class="sidebar">
        <div class="sidebar-header">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color: var(--accent);"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"></path><polyline points="3.27 6.96 12 12.01 20.73 6.96"></polyline><line x1="12" y1="22.08" x2="12" y2="12"></line></svg>
            <h1>Trace & Eval Platform</h1>
        </div>
        <div class="trace-list" id="trace-list">
            <!-- Dynamic Trace Items -->
        </div>
    </div>

    <div class="main-content">
        <div class="main-header">
            <h2 id="active-trace-name">Select a trace to view details</h2>
            <div id="connection-status" style="font-size: 0.8rem; color: var(--success); display: flex; align-items: center; gap: 6px;">
                <span style="width: 8px; height: 8px; border-radius: 50%; background-color: var(--success); display: inline-block;"></span>
                Live Connected
            </div>
        </div>

        <div class="stats-grid">
            <div class="stat-card">
                <span class="label">Total Latency</span>
                <span class="value" id="stat-latency">0.00s</span>
            </div>
            <div class="stat-card">
                <span class="label">Total Token Usage</span>
                <span class="value" id="stat-tokens">0</span>
            </div>
            <div class="stat-card">
                <span class="label">Estimated Cost</span>
                <span class="value" id="stat-cost">$0.000</span>
            </div>
            <div class="stat-card">
                <span class="label">Guardrails Status</span>
                <span class="value" id="stat-guardrails" style="color: var(--text-secondary);">N/A</span>
            </div>
        </div>

        <div class="trace-view-container">
            <div class="panel">
                <div class="panel-header">Trace Spans</div>
                <div class="panel-body" id="span-tree">
                    <!-- Dynamic Span Tree -->
                </div>
            </div>

            <div class="panel">
                <div class="panel-header">Span Details & Evaluation</div>
                <div class="panel-body" id="span-details">
                    <p style="color: var(--text-secondary); text-align: center; margin-top: 40px;">Select a span to view details & real-time evaluation logs.</p>
                </div>
            </div>
        </div>
    </div>

    <script>
        let allTraces = {};
        let activeTraceId = null;
        let activeSpanId = null;

        // Establish WebSocket Connection
        const wsProtocol = window.location.protocol === "https:" ? "wss:" : "ws:";
        const socket = new WebSocket(`${wsProtocol}//${window.location.host}/ws`);

        socket.onmessage = (event) => {
            const message = JSON.parse(event.data);
            if (message.type === "init") {
                message.data.forEach(trace => {
                    allTraces[trace.trace_id] = trace;
                });
                renderTraceList();
            } else if (message.type === "trace_update") {
                const trace = message.data;
                allTraces[trace.trace_id] = trace;
                renderTraceList();
                if (activeTraceId === trace.trace_id) {
                    renderActiveTrace();
                }
            }
        };

        socket.onclose = () => {
            const status = document.getElementById("connection-status");
            status.style.color = "var(--error)";
            status.innerHTML = `<span style="width: 8px; height: 8px; border-radius: 50%; background-color: var(--error); display: inline-block;"></span> Disconnected`;
        };

        function renderTraceList() {
            const listEl = document.getElementById("trace-list");
            listEl.innerHTML = "";
            
            Object.values(allTraces).sort((a,b) => b.created_at - a.created_at).forEach(trace => {
                const item = document.createElement("div");
                item.className = `trace-item ${activeTraceId === trace.trace_id ? 'active' : ''}`;
                item.onclick = () => selectTrace(trace.trace_id);
                
                const totalTokens = trace.spans.reduce((sum, s) => sum + (s.tokens_used || 0), 0);
                
                item.innerHTML = `
                    <div class="trace-item-title">${trace.name}</div>
                    <div class="trace-item-meta">
                        <span>Spans: ${trace.spans.length}</span>
                        <span>Tokens: ${totalTokens}</span>
                    </div>
                `;
                listEl.appendChild(item);
            });
        }

        function selectTrace(traceId) {
            activeTraceId = traceId;
            activeSpanId = null;
            renderTraceList();
            renderActiveTrace();
        }

        function renderActiveTrace() {
            const trace = allTraces[activeTraceId];
            if (!trace) return;

            document.getElementById("active-trace-name").textContent = trace.name;

            // Calculate stats
            let totalTokens = 0;
            let totalCost = 0;
            let start = Infinity;
            let end = 0;
            let guardrailsPassed = true;
            let hasGuardrails = false;

            trace.spans.forEach(s => {
                totalTokens += (s.tokens_used || 0);
                totalCost += (s.estimated_cost || 0.0);
                if (s.start_time < start) start = s.start_time;
                if (s.end_time && s.end_time > end) end = s.end_time;
                
                if (s.eval_results && s.eval_results.guardrails) {
                    hasGuardrails = true;
                    if (!s.eval_results.guardrails.passed) {
                        guardrailsPassed = false;
                    }
                }
            });

            const latency = (end > start) ? (end - start) : 0.0;

            document.getElementById("stat-latency").textContent = `${latency.toFixed(2)}s`;
            document.getElementById("stat-tokens").textContent = totalTokens.toLocaleString();
            document.getElementById("stat-cost").textContent = `$${totalCost.toFixed(5)}`;
            
            const grEl = document.getElementById("stat-guardrails");
            if (hasGuardrails) {
                grEl.textContent = guardrailsPassed ? "PASSED" : "FAILED";
                grEl.style.color = guardrailsPassed ? "var(--success)" : "var(--error)";
            } else {
                grEl.textContent = "N/A";
                grEl.style.color = "var(--text-secondary)";
            }

            // Render Spans Tree
            const treeEl = document.getElementById("span-tree");
            treeEl.innerHTML = "";

            trace.spans.forEach(span => {
                const node = document.createElement("div");
                node.className = `span-node ${activeSpanId === span.span_id ? 'active' : ''}`;
                node.onclick = (e) => {
                    e.stopPropagation();
                    selectSpan(span.span_id);
                };

                const spanLatency = span.end_time ? (span.end_time - span.start_time).toFixed(2) : 'N/A';

                node.innerHTML = `
                    <div class="span-header">
                        <span class="span-name">${span.name}</span>
                        <span class="span-badge ${span.status}">${span.status}</span>
                    </div>
                    <div class="span-meta">
                        <span>Latency: ${spanLatency}s</span>
                        <span>Tokens: ${span.tokens_used}</span>
                    </div>
                `;
                treeEl.appendChild(node);
            });

            if (activeSpanId) {
                renderSpanDetails();
            }
        }

        function selectSpan(spanId) {
            activeSpanId = spanId;
            renderActiveTrace();
            renderSpanDetails();
        }

        function renderSpanDetails() {
            const trace = allTraces[activeTraceId];
            if (!trace) return;
            const span = trace.spans.find(s => s.span_id === activeSpanId);
            const detailEl = document.getElementById("span-details");
            if (!span) {
                detailEl.innerHTML = `<p style="color: var(--text-secondary); text-align: center; margin-top: 40px;">Select a span to view details & real-time evaluation logs.</p>`;
                return;
            }

            let evalHtml = "";
            if (span.eval_results && Object.keys(span.eval_results).length > 0) {
                const gr = span.eval_results.guardrails;
                const grClass = gr ? (gr.passed ? 'pass' : 'fail') : 'warn';
                const grText = gr ? `Guardrails: ${gr.passed ? 'Passed' : 'PII Leak'}` : 'Guardrails: N/A';

                const gd = span.eval_results.groundedness;
                const gdClass = gd ? (gd.score >= 0.8 ? 'pass' : 'warn') : 'warn';
                const gdText = gd ? `Groundedness: ${gd.score * 100}%` : 'Groundedness: N/A';

                const lat = span.eval_results.latency_check;
                const latClass = lat ? (lat.status === 'PASS' ? 'pass' : 'warn') : 'warn';
                const latText = lat ? `Latency: ${lat.latency_seconds}s (${lat.status})` : 'Latency: N/A';

                evalHtml = `
                    <div class="detail-section">
                        <h4>Evaluation Results</h4>
                        <div class="eval-pill ${grClass}">${grText}</div>
                        <div class="eval-pill ${gdClass}">${gdText}</div>
                        <div class="eval-pill ${latClass}">${latText}</div>
                        ${gr && !gr.passed ? `<p style="color: var(--error); font-size: 0.8rem; margin-top: 8px;">⚠️ ${gr.reason}</p>` : ''}
                    </div>
                `;
            } else {
                evalHtml = `
                    <div class="detail-section">
                        <h4>Evaluation Results</h4>
                        <p style="color: var(--text-secondary); font-size: 0.85rem;">Running evaluations in background thread...</p>
                    </div>
                `;
            }

            detailEl.innerHTML = `
                <div style="display: flex; flex-direction: column; gap: 20px;">
                    <div>
                        <h3 style="font-size: 1.1rem; margin-bottom: 4px;">${span.name}</h3>
                        <span style="font-size: 0.75rem; color: var(--text-secondary);">ID: ${span.span_id}</span>
                    </div>

                    ${evalHtml}

                    <div class="detail-section">
                        <h4>Input Parameters</h4>
                        <div class="code-box">${typeof span.input_data === 'object' ? JSON.stringify(span.input_data, null, 2) : span.input_data}</div>
                    </div>

                    <div class="detail-section">
                        <h4>Output Response</h4>
                        <div class="code-box" style="color: #a7f3d0;">${typeof span.output_data === 'object' ? JSON.stringify(span.output_data, null, 2) : span.output_data}</div>
                    </div>
                </div>
            `;
        }
    </script>
</body>
</html>
"""

@app.get("/")
async def get_dashboard():
    return HTMLResponse(content=DASHBOARD_HTML)
