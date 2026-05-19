"""Pre-commit hook — rejeita classes ``*Skill`` que não herdam de ``ObservableSkill``.

Defesa em profundidade: a metaclass já força contrato em runtime, mas este
hook captura o erro no commit (mais cedo, mais barato).

Heurística leve baseada em AST — sem importar o módulo (importar pode falhar
por dependências de dev). Classes cujo nome termina em ``Skill`` e que não
listam ``ObservableSkill`` (ou subclasse conhecida) em suas bases são
sinalizadas.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

_ALLOWED_BASES = {"ObservableSkill"}
# Caminhos onde o contrato vale. Mantemos restrito a ``src/enzo`` por agora.
_TARGET_ROOTS = ("src/enzo",)
_EXEMPT_FILES = {
    "src/enzo/core/observable_skill.py",  # definição da própria base
}


def violates(path: Path, source: str) -> list[str]:
    issues: list[str] = []
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as exc:
        return [f"{path}: SyntaxError ({exc.msg})"]

    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        if not node.name.endswith("Skill"):
            continue
        if node.name in {"ObservableSkill", "BaseSkill"}:
            continue
        bases = {_name_of(b) for b in node.bases}
        if not (bases & _ALLOWED_BASES):
            issues.append(
                f"{path}:{node.lineno}: class {node.name} must inherit "
                f"from ObservableSkill (bases: {sorted(bases)})"
            )
    return issues


def _name_of(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return "<expr>"


def main(argv: list[str]) -> int:
    targets = argv[1:] or [
        str(p) for root in _TARGET_ROOTS for p in Path(root).rglob("*.py") if p.is_file()
    ]
    all_issues: list[str] = []
    for raw in targets:
        path = Path(raw)
        if str(path).replace("\\", "/") in _EXEMPT_FILES:
            continue
        if not path.is_file() or path.suffix != ".py":
            continue
        if not any(str(path).replace("\\", "/").startswith(r) for r in _TARGET_ROOTS):
            continue
        all_issues.extend(violates(path, path.read_text(encoding="utf-8")))
    for issue in all_issues:
        print(issue, file=sys.stderr)
    return 1 if all_issues else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
