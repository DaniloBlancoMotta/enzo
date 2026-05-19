"""`enzo validate <file>` — validates Python files for Enzo best practices."""

from __future__ import annotations

import ast
import json as _json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console


def validate(
    file: Annotated[
        Path,
        typer.Argument(help="Python file to validate against Enzo conventions."),
    ],
    json: Annotated[
        bool,
        typer.Option("--json", help="Output JSON (machine-readable for agents/harnesses)."),
    ] = False,
) -> None:
    """Validates a Python file for Enzo SDK usage patterns."""
    console = Console()
    if not file.exists():
        _report(console, json, str(file), [], [f"File not found: {file}"])
        raise typer.Exit(code=1)

    source = file.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source, filename=str(file))
    except SyntaxError as exc:
        _report(console, json, str(file), [], [f"Syntax error: {exc}"])
        raise typer.Exit(code=1) from None

    warnings: list[str] = []
    errors: list[str] = []
    _check_tree(tree, warnings, errors)
    _report(console, json, str(file), warnings, errors)
    if errors:
        raise typer.Exit(code=1)


def _check_tree(tree: ast.Module, warnings: list[str], errors: list[str]) -> None:
    imports = _collect_imports(tree)
    classes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]

    has_observable = any("ObservableSkill" in imp for imp in imports)
    has_mask = any("mask" in imp or "pii_masking" in imp or "PIIMasker" in imp for imp in imports)
    has_audit = any("AuditLog" in imp or "audit_log" in imp for imp in imports)
    has_cost = any("CostTracker" in imp or "cost" in imp for imp in imports)

    for cls in classes:
        bases = [_name(b) for b in cls.bases]
        if "ObservableSkill" in bases:
            has_run = any(
                isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "run"
                for n in ast.walk(cls)
            )
            if not has_run:
                errors.append(f"Class {cls.name} extends ObservableSkill but has no run() method")

    if has_observable and not has_mask:
        warnings.append("Using ObservableSkill without PII masking — consider importing enzo.compliance.mask")
    if has_observable and not has_audit:
        warnings.append("Using ObservableSkill without AuditLog — consider enzo.compliance.AuditLog for traceability")
    if has_observable and not has_cost:
        warnings.append("Using ObservableSkill without CostTracker — consider enzo.cost for spend tracking")

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func_name = _name(node.func)
            if func_name and "api_key" in func_name.lower():
                for kw in node.keywords:
                    if isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        errors.append(f"Hardcoded API key detected in call to {func_name} (line {node.lineno})")


def _collect_imports(tree: ast.Module) -> list[str]:
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            for alias in node.names:
                imports.append(f"{module}.{alias.name}")
    return imports


def _name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


def _report(console: Console, as_json: bool, file: str, warnings: list[str], errors: list[str]) -> None:
    if as_json:
        print(_json.dumps({
            "file": file,
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
        }, indent=2))
        return
    if errors:
        for e in errors:
            console.print(f"  [red]ERROR[/red] {e}")
    if warnings:
        for w in warnings:
            console.print(f"  [yellow]WARN[/yellow] {w}")
    if not errors and not warnings:
        console.print(f"  [green]OK[/green] {file}")
    elif not errors:
        console.print(f"  [green]OK[/green] {file} ({len(warnings)} warning(s))")
