"""Tool definitions for the Enzo MCP server.

Each tool is a plain function that returns a JSON-serializable dict.
The server module handles the MCP JSON-RPC framing.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from ..cli.explain_cmd import _CONCEPTS
from ..cli.init_cmd import _KNOWN_SCENARIOS, _SCENARIO_DESCRIPTIONS, _TEMPLATES_DIR
from ..compliance.pii_masking import default_patterns, mask


def tool_explain(concept: str) -> dict[str, Any]:
    if concept == "list":
        return {"concepts": sorted(_CONCEPTS)}
    body = _CONCEPTS.get(concept.lower())
    if body is None:
        return {"error": f"unknown concept: {concept}", "available": sorted(_CONCEPTS)}
    return {"concept": concept.lower(), "body": body.strip()}


def tool_list_scenarios() -> dict[str, Any]:
    return {
        "scenarios": [
            {"name": s, "description": _SCENARIO_DESCRIPTIONS.get(s, "")}
            for s in _KNOWN_SCENARIOS
        ]
    }


def tool_init_scenario(scenario: str, target: str | None = None) -> dict[str, Any]:
    import shutil

    if scenario not in _KNOWN_SCENARIOS:
        return {"error": f"unknown scenario: {scenario}", "available": list(_KNOWN_SCENARIOS)}
    src = _TEMPLATES_DIR / scenario
    if not src.exists():
        return {"error": f"template missing: {src}"}
    dest = Path(target) if target else Path.cwd() / scenario
    if dest.exists() and any(dest.iterdir()):
        return {"error": f"{dest} exists and is non-empty"}
    shutil.copytree(src, dest)
    return {"scaffolded": scenario, "path": str(dest)}


def tool_mask_pii(text: str) -> dict[str, Any]:
    result = mask(text)
    return {"masked_text": result.text, "changed": result.changed, "hits": result.hits}


def tool_validate(file_path: str) -> dict[str, Any]:
    path = Path(file_path)
    if not path.exists():
        return {"file": file_path, "valid": False, "errors": [f"File not found: {file_path}"], "warnings": []}
    source = path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source, filename=file_path)
    except SyntaxError as exc:
        return {"file": file_path, "valid": False, "errors": [f"Syntax error: {exc}"], "warnings": []}

    from ..cli.validate_cmd import _check_tree

    warnings: list[str] = []
    errors: list[str] = []
    _check_tree(tree, warnings, errors)
    return {"file": file_path, "valid": len(errors) == 0, "errors": errors, "warnings": warnings}


def tool_default_patterns() -> dict[str, Any]:
    return {"patterns": {k: v.pattern for k, v in default_patterns().items()}}


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "enzo_explain",
        "description": "Explains an Enzo SDK concept (observability, evals, latency, cost, guardrails, compliance, routing). Pass 'list' to see all concepts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "concept": {"type": "string", "description": "Concept name or 'list'"},
            },
            "required": ["concept"],
        },
    },
    {
        "name": "enzo_list_scenarios",
        "description": "Lists available Enzo project templates/scenarios for scaffolding.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "enzo_init",
        "description": "Scaffolds a new Enzo project from a scenario template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario": {"type": "string", "description": "Scenario name (rag_observado, agent_tools, classifier_calibrado)"},
                "target": {"type": "string", "description": "Target directory (optional)"},
            },
            "required": ["scenario"],
        },
    },
    {
        "name": "enzo_mask_pii",
        "description": "Masks PII in text (emails, CPF, CNPJ, phone numbers, JWT, API keys).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text to mask"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "enzo_validate",
        "description": "Validates a Python file for Enzo SDK best practices (ObservableSkill contract, PII masking, audit logging).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path to Python file"},
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "enzo_pii_patterns",
        "description": "Returns the default PII detection regex patterns used by enzo.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]

TOOL_DISPATCH: dict[str, Any] = {
    "enzo_explain": lambda args: tool_explain(args["concept"]),
    "enzo_list_scenarios": lambda args: tool_list_scenarios(),
    "enzo_init": lambda args: tool_init_scenario(args["scenario"], args.get("target")),
    "enzo_mask_pii": lambda args: tool_mask_pii(args["text"]),
    "enzo_validate": lambda args: tool_validate(args["file_path"]),
    "enzo_pii_patterns": lambda args: tool_default_patterns(),
}
