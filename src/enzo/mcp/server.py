"""MCP JSON-RPC stdio server for Enzo.

Implements the Model Context Protocol (MCP) 2024-11-05 spec over stdin/stdout.
Claude Code and Codex CLI connect to this server to access enzo tools.

Usage:
    python -m enzo.mcp          # starts stdio server
    enzo serve --mcp            # same, via CLI
"""

from __future__ import annotations

import json
import logging
import sys
from typing import Any

from .tools import TOOL_DEFINITIONS, TOOL_DISPATCH

_LOG = logging.getLogger("enzo.mcp")

_SERVER_INFO = {
    "name": "enzo",
    "version": "0.1.0",
}

_CAPABILITIES: dict[str, Any] = {
    "tools": {},
}


def _make_response(id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id, "result": result}


def _make_error(id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id, "error": {"code": code, "message": message}}


def _handle_initialize(id: Any, params: dict[str, Any]) -> dict[str, Any]:
    return _make_response(id, {
        "protocolVersion": "2024-11-05",
        "serverInfo": _SERVER_INFO,
        "capabilities": _CAPABILITIES,
    })


def _handle_tools_list(id: Any, params: dict[str, Any]) -> dict[str, Any]:
    return _make_response(id, {"tools": TOOL_DEFINITIONS})


def _handle_tools_call(id: Any, params: dict[str, Any]) -> dict[str, Any]:
    name = params.get("name", "")
    arguments = params.get("arguments", {})
    handler = TOOL_DISPATCH.get(name)
    if handler is None:
        return _make_error(id, -32602, f"Unknown tool: {name}")
    try:
        result = handler(arguments)
        return _make_response(id, {
            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}],
        })
    except Exception as exc:
        _LOG.exception("Tool %s failed", name)
        return _make_response(id, {
            "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
            "isError": True,
        })


_HANDLERS: dict[str, Any] = {
    "initialize": _handle_initialize,
    "tools/list": _handle_tools_list,
    "tools/call": _handle_tools_call,
}


def _handle_message(raw: str) -> dict[str, Any] | None:
    try:
        msg = json.loads(raw)
    except json.JSONDecodeError:
        return _make_error(None, -32700, "Parse error")

    method = msg.get("method")
    msg_id = msg.get("id")

    if method == "notifications/initialized":
        return None

    if method == "ping":
        return _make_response(msg_id, {})

    handler = _HANDLERS.get(str(method))
    if handler is None:
        if msg_id is not None:
            return _make_error(msg_id, -32601, f"Method not found: {method}")
        return None

    result: dict[str, Any] = handler(msg_id, msg.get("params", {}))
    return result


def serve() -> None:
    """Run the MCP server over stdio (blocking)."""
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    _LOG.info("enzo MCP server starting (stdio)")

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        response = _handle_message(line)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
