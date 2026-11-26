"""ASGI entry point: ``uvicorn agent_telemetry.main:app``."""

from agent_telemetry.app import create_app

app = create_app()
