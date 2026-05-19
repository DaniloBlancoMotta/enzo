"""Tests for enzo.mcp.server — MCP JSON-RPC protocol."""

from __future__ import annotations

import json

from enzo.mcp.server import _handle_message


class TestMCPProtocol:
    def test_initialize(self) -> None:
        msg = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        resp = _handle_message(msg)
        assert resp is not None
        assert resp["id"] == 1
        result = resp["result"]
        assert result["protocolVersion"] == "2024-11-05"
        assert result["serverInfo"]["name"] == "enzo"
        assert "tools" in result["capabilities"]

    def test_ping(self) -> None:
        msg = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping", "params": {}})
        resp = _handle_message(msg)
        assert resp is not None
        assert resp["id"] == 2
        assert resp["result"] == {}

    def test_notifications_initialized_returns_none(self) -> None:
        msg = json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})
        resp = _handle_message(msg)
        assert resp is None

    def test_tools_list(self) -> None:
        msg = json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}})
        resp = _handle_message(msg)
        assert resp is not None
        tools = resp["result"]["tools"]
        names = {t["name"] for t in tools}
        assert "enzo_explain" in names
        assert "enzo_mask_pii" in names
        assert "enzo_validate" in names
        assert "enzo_list_scenarios" in names
        assert "enzo_init" in names
        assert "enzo_pii_patterns" in names

    def test_tools_call_explain(self) -> None:
        msg = json.dumps({
            "jsonrpc": "2.0", "id": 4,
            "method": "tools/call",
            "params": {"name": "enzo_explain", "arguments": {"concept": "list"}},
        })
        resp = _handle_message(msg)
        assert resp is not None
        content = json.loads(resp["result"]["content"][0]["text"])
        assert "concepts" in content
        assert "observability" in content["concepts"]

    def test_tools_call_mask_pii(self) -> None:
        msg = json.dumps({
            "jsonrpc": "2.0", "id": 5,
            "method": "tools/call",
            "params": {"name": "enzo_mask_pii", "arguments": {"text": "email: foo@bar.com"}},
        })
        resp = _handle_message(msg)
        assert resp is not None
        content = json.loads(resp["result"]["content"][0]["text"])
        assert content["changed"] is True
        assert "<MASKED:EMAIL>" in content["masked_text"]

    def test_tools_call_pii_patterns(self) -> None:
        msg = json.dumps({
            "jsonrpc": "2.0", "id": 6,
            "method": "tools/call",
            "params": {"name": "enzo_pii_patterns", "arguments": {}},
        })
        resp = _handle_message(msg)
        assert resp is not None
        content = json.loads(resp["result"]["content"][0]["text"])
        assert "EMAIL" in content["patterns"]

    def test_tools_call_unknown_tool(self) -> None:
        msg = json.dumps({
            "jsonrpc": "2.0", "id": 7,
            "method": "tools/call",
            "params": {"name": "nonexistent", "arguments": {}},
        })
        resp = _handle_message(msg)
        assert resp is not None
        assert "error" in resp
        assert resp["error"]["code"] == -32602

    def test_unknown_method(self) -> None:
        msg = json.dumps({"jsonrpc": "2.0", "id": 8, "method": "foo/bar", "params": {}})
        resp = _handle_message(msg)
        assert resp is not None
        assert "error" in resp
        assert resp["error"]["code"] == -32601

    def test_parse_error(self) -> None:
        resp = _handle_message("not json at all")
        assert resp is not None
        assert resp["error"]["code"] == -32700

    def test_tools_call_list_scenarios(self) -> None:
        msg = json.dumps({
            "jsonrpc": "2.0", "id": 9,
            "method": "tools/call",
            "params": {"name": "enzo_list_scenarios", "arguments": {}},
        })
        resp = _handle_message(msg)
        assert resp is not None
        content = json.loads(resp["result"]["content"][0]["text"])
        assert "scenarios" in content
        names = [s["name"] for s in content["scenarios"]]
        assert "rag_observado" in names
