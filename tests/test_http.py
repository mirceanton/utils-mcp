from datetime import UTC, datetime

from starlette.testclient import TestClient

from utils_mcp.config import Settings
from utils_mcp.server import create_app


def test_health_and_mcp_tool_call():
    settings = Settings()

    def clock():
        return datetime(2026, 1, 15, 12, 0, tzinfo=UTC)

    with TestClient(create_app(settings, clock)) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        response = client.post(
            "/mcp",
            headers={"Accept": "application/json, text/event-stream"},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "resolve_period", "arguments": {"period": "last_month"}},
            },
        )
        assert response.status_code == 200
        assert "2025-12-01" in response.text
        assert "2025-12-31" in response.text
