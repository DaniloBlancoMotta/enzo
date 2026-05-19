"""Enzo MCP server — exposes enzo tools via Model Context Protocol (stdio).

Usage with Claude Code::

    # In .claude/settings.json or project settings:
    {
      "mcpServers": {
        "enzo": {
          "command": "python",
          "args": ["-m", "enzo.mcp"]
        }
      }
    }

Usage with Codex CLI::

    # In .codex/config.json:
    {
      "mcpServers": {
        "enzo": {
          "command": "python",
          "args": ["-m", "enzo.mcp"]
        }
      }
    }
"""

from __future__ import annotations

from .server import serve

__all__ = ["serve"]
