"""Schemas dos golden datasets em YAML.

Estrutura esperada::

    name: rag_observado_qa
    capability: evals
    version: 1
    slo:
      pass_rate_min: 0.85
      latency_p95_ms_max: 2500
      cost_per_request_usd_max: 0.015
    runs_per_case: 10
    cases:
      - id: capital-br
        input: "Qual é a capital do Brasil?"
        asserts:
          - kind: contains
            value: "Brasília"
            case_sensitive: false

Não usamos Pydantic para evitar dep transitiva no extras ``evals``. Schemas
são dataclasses com :func:`from_mapping` que valida campos obrigatórios.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


def _require(d: Mapping[str, Any], key: str, ctx: str) -> Any:
    if key not in d:
        raise ValueError(f"missing required field '{key}' in {ctx}")
    return d[key]


@dataclass(slots=True, frozen=True)
class SLOSpec:
    """Service-level objectives medidos contra o dataset completo."""

    pass_rate_min: float = 0.0
    latency_p95_ms_max: float | None = None
    cost_per_request_usd_max: float | None = None

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any] | None) -> SLOSpec:
        if not raw:
            return cls()
        return cls(
            pass_rate_min=float(raw.get("pass_rate_min", 0.0)),
            latency_p95_ms_max=_optional_float(raw.get("latency_p95_ms_max")),
            cost_per_request_usd_max=_optional_float(raw.get("cost_per_request_usd_max")),
        )


@dataclass(slots=True, frozen=True)
class AssertSpec:
    """Um assertivo a aplicar à saída do agente."""

    kind: str
    value: str | None = None
    case_sensitive: bool = True
    pattern: str | None = None
    prompt: str | None = None
    expected: str | None = None

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any], ctx: str) -> AssertSpec:
        kind = _require(raw, "kind", ctx)
        return cls(
            kind=str(kind),
            value=_optional_str(raw.get("value")),
            case_sensitive=bool(raw.get("case_sensitive", True)),
            pattern=_optional_str(raw.get("pattern")),
            prompt=_optional_str(raw.get("prompt")),
            expected=_optional_str(raw.get("expected")),
        )


@dataclass(slots=True, frozen=True)
class CaseSpec:
    """Um caso de teste do dataset."""

    id: str
    input: str
    asserts: tuple[AssertSpec, ...] = field(default_factory=tuple)
    tags: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> CaseSpec:
        case_id = str(_require(raw, "id", "case"))
        return cls(
            id=case_id,
            input=str(_require(raw, "input", f"case {case_id}")),
            asserts=tuple(
                AssertSpec.from_mapping(a, f"case {case_id} assert#{i}")
                for i, a in enumerate(raw.get("asserts", ()) or ())
            ),
            tags=tuple(str(t) for t in raw.get("tags", ()) or ()),
        )


@dataclass(slots=True, frozen=True)
class GoldenSpec:
    """Spec carregado do YAML — imutável."""

    name: str
    capability: str
    version: int
    runs_per_case: int
    slo: SLOSpec
    cases: tuple[CaseSpec, ...]

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> GoldenSpec:
        name = str(_require(raw, "name", "golden"))
        cases_raw = raw.get("cases") or ()
        if not cases_raw:
            raise ValueError(f"golden '{name}' has no cases")
        runs = int(raw.get("runs_per_case", 1))
        if runs < 1:
            raise ValueError(f"golden '{name}' has invalid runs_per_case={runs}")
        return cls(
            name=name,
            capability=str(raw.get("capability", "")),
            version=int(raw.get("version", 1)),
            runs_per_case=runs,
            slo=SLOSpec.from_mapping(raw.get("slo")),
            cases=tuple(CaseSpec.from_mapping(c) for c in cases_raw),
        )


def _optional_float(raw: Any) -> float | None:
    return None if raw is None else float(raw)


def _optional_str(raw: Any) -> str | None:
    return None if raw is None else str(raw)
