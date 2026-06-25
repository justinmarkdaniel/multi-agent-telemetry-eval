# Multi-Agent Telemetry & Eval Platform

Real-time observability and safety evaluation for multi-agent LLM systems. Captures span-level traces across agent calls, runs background evaluations (PII guardrails, groundedness, latency), and exposes everything via a live-updating dashboard.

## Why This Matters

Multi-agent systems are hard to debug. This platform captures the execution graph (planner → retriever → responder), tracks tokens and cost per step, and runs safety checks asynchronously. At a glance, you see *why* the system behaved the way it did—and where it failed safety checks.

## Architecture

- **Span Tracing**: Hierarchical parent-child relationship capturing agent execution order
- **Live Updates**: WebSocket connection broadcasts trace updates in real-time
- **Background Evals**: Async evaluation thread runs guardrails, groundedness scoring, and latency checks without blocking the ingest path
- **In-Memory State**: Fast iteration during development; swap for Postgres/DynamoDB in production

The evaluations are intentionally simple (regex PII detection, heuristic groundedness) to signal the *pattern*—production systems extend these with LLM-as-a-judge.

## Quick Start

```bash
pip install -r requirements.txt

# Terminal 1: Start server
uvicorn app:app --reload

# Terminal 2: Run test simulation
python test_client.py

# Open browser to http://localhost:8000
```

The test simulation sends 4 spans representing a customer support flow. Watch the dashboard populate and the PII detection flag the responder's API key leak.

## What This Demonstrates

- **Async Patterns**: Background evaluation thread + WebSocket broadcasting
- **Structured Tracing**: Parent-span relationships and span-level metadata (tokens, cost, status)
- **Safety by Design**: Evaluation checks run on every completed span (guardrails, groundedness, latency)
- **Production-Ready Observability**: Token accounting + cost estimation at span granularity
- **Frontend Competence**: Real-time updates, responsive UI, status indicators
