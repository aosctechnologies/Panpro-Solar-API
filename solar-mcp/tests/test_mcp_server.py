"""Unit and integration tests for Panpro Solar MCP Server."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from server import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_root_index_endpoint(client: TestClient) -> None:
    """Verify / returns 200 OK and service overview."""
    resp = client.get("/")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "online"
    assert "panpro-solar-mcp" in data["service"]
    assert "endpoints" in data


def test_health_check_endpoint(client: TestClient) -> None:
    """Verify /health returns 200 OK and healthy status."""
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert "panpro-solar-mcp" in data["service"]


def test_server_info_endpoint(client: TestClient) -> None:
    """Verify /info returns registered MCP tools."""
    resp = client.get("/info")
    assert resp.status_code == 200
    data = resp.json()
    assert "tools" in data
    assert "search_address" in data["tools"]
    assert "analyze_solar_potential" in data["tools"]
    assert "calculate_solar_quotation" in data["tools"]


def test_mcp_call_system_health(client: TestClient) -> None:
    """Verify /mcp/call executing system_health tool."""
    resp = client.post("/mcp/call", json={"name": "system_health", "arguments": {}})
    assert resp.status_code == 200
    data = resp.json()
    assert data["tool"] == "system_health"
    assert data["result"]["status"] == "healthy"


def test_mcp_call_invalid_tool_returns_404(client: TestClient) -> None:
    """Verify calling an unknown tool returns 404."""
    resp = client.post("/mcp/call", json={"name": "non_existent_tool", "arguments": {}})
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()
