"""Built-in assertions para golden datasets.

Cada assertivo tem ``kind`` (string) e parâmetros específicos. Suportamos no
MVP:

- ``contains`` — substring (``case_sensitive`` opcional, default True)
- ``not_contains`` — negação simétrica
- ``regex`` — :func:`re.search` no output
- ``equals`` — igualdade exata após ``strip()``
- ``llm_judge`` — *registrado* mas requer ``judge_fn`` no runner; sem ele,
  retorna :class:`AssertionResult.skipped` com motivo. Não bloqueia o flow.

Extensões futuras (não MVP): ``json_schema``, ``embedding_similarity``,
``tool_called_with``.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from .schemas import AssertSpec

_KNOWN_KINDS = frozenset({"contains", "not_contains", "regex", "equals", "llm_judge"})


@dataclass(slots=True, frozen=True)
class AssertionResult:
    """Resultado de aplicar um assertivo a uma saída."""

    kind: str
    passed: bool
    detail: str = ""
    skipped: bool = False

    @classmethod
    def passing(cls, kind: str, detail: str = "") -> AssertionResult:
        return cls(kind=kind, passed=True, detail=detail)

    @classmethod
    def failing(cls, kind: str, detail: str) -> AssertionResult:
        return cls(kind=kind, passed=False, detail=detail)

    @classmethod
    def skip(cls, kind: str, reason: str) -> AssertionResult:
        return cls(kind=kind, passed=False, detail=reason, skipped=True)


def run_assert(spec: AssertSpec, output: str, *, judge_fn: Callable[..., bool] | None = None) -> AssertionResult:
    """Aplica ``spec`` ao ``output`` retornando :class:`AssertionResult`.

    :param judge_fn: callable opcional usado pelo kind ``llm_judge``. Assina-
        tura: ``judge_fn(prompt: str, expected: str | None) -> bool``.
    """
    kind = spec.kind.lower().strip()
    if kind not in _KNOWN_KINDS:
        return AssertionResult.skip(kind, f"unknown assertion kind: {kind!r}")

    if kind == "contains":
        return _contains(spec, output, expect=True)
    if kind == "not_contains":
        return _contains(spec, output, expect=False)
    if kind == "regex":
        return _regex(spec, output)
    if kind == "equals":
        return _equals(spec, output)
    if kind == "llm_judge":
        return _llm_judge(spec, judge_fn)
    # cobertura defensiva
    return AssertionResult.skip(kind, "unreachable")


def _contains(spec: AssertSpec, output: str, *, expect: bool) -> AssertionResult:
    if spec.value is None:
        return AssertionResult.skip(spec.kind, "missing 'value' for contains")
    haystack = output if spec.case_sensitive else output.lower()
    needle = spec.value if spec.case_sensitive else spec.value.lower()
    found = needle in haystack
    if found == expect:
        return AssertionResult.passing(spec.kind, detail=f"value={spec.value!r}")
    return AssertionResult.failing(
        spec.kind,
        detail=(
            f"expected {'to contain' if expect else 'NOT to contain'} {spec.value!r}; "
            f"got: {output[:120]!r}{'…' if len(output) > 120 else ''}"
        ),
    )


def _regex(spec: AssertSpec, output: str) -> AssertionResult:
    if not spec.pattern:
        return AssertionResult.skip(spec.kind, "missing 'pattern' for regex")
    try:
        flags = 0 if spec.case_sensitive else re.IGNORECASE
        if re.search(spec.pattern, output, flags):
            return AssertionResult.passing(spec.kind, detail=f"pattern={spec.pattern!r}")
        return AssertionResult.failing(spec.kind, detail=f"pattern {spec.pattern!r} did not match")
    except re.error as exc:
        return AssertionResult.skip(spec.kind, f"invalid regex: {exc}")


def _equals(spec: AssertSpec, output: str) -> AssertionResult:
    if spec.value is None:
        return AssertionResult.skip(spec.kind, "missing 'value' for equals")
    left = output.strip()
    right = spec.value.strip()
    if not spec.case_sensitive:
        left = left.lower()
        right = right.lower()
    if left == right:
        return AssertionResult.passing(spec.kind)
    return AssertionResult.failing(
        spec.kind,
        detail=f"expected {right!r}, got {left!r}",
    )


def _llm_judge(spec: AssertSpec, judge_fn: Callable[..., bool] | None) -> AssertionResult:
    if judge_fn is None:
        return AssertionResult.skip(
            spec.kind, "no judge_fn provided; pass judge_fn= to run_dataset"
        )
    if not spec.prompt:
        return AssertionResult.skip(spec.kind, "missing 'prompt' for llm_judge")
    try:
        verdict = bool(judge_fn(spec.prompt, spec.expected))
    except Exception as exc:
        return AssertionResult.skip(spec.kind, f"judge_fn raised: {exc}")
    if verdict:
        return AssertionResult.passing(spec.kind)
    return AssertionResult.failing(spec.kind, detail="judge returned False")
