"""Token + dollar tracking via OpenTelemetry metrics + audit-friendly events.

Cada chamada de provider passa por :meth:`CostTracker.record`, que:

1. Calcula custo USD baseado em :class:`Pricing` registrado por modelo.
2. Emite um span attribute ``enzo.cost.usd`` no span ativo (se houver).
3. Atualiza counters OTel: ``enzo.tokens.input``, ``enzo.tokens.output``,
   ``enzo.cost.usd`` — dimensionados por ``model``, ``feature``, ``user_id``.
4. Anexa o evento ao audit log se ``audit_log=`` for fornecido.

Pricing inicial (Maio/2026 — atualize conforme contratos vigentes):

==========================  =====================
Modelo                       USD / 1M tokens (in/out)
==========================  =====================
claude-sonnet-4-6           3.00 / 15.00
claude-haiku-4-5            0.80 / 4.00
claude-opus-4-7             15.00 / 75.00
gpt-4o                      5.00 / 15.00
gpt-4o-mini                 0.15 / 0.60
gemini-1.5-pro              1.25 / 5.00
==========================  =====================
"""

from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock
from typing import Any

from opentelemetry import metrics, trace

_meter = metrics.get_meter("enzo.cost")
_tokens_in_counter = _meter.create_counter(
    "enzo.tokens.input", description="Input tokens by model/feature/user"
)
_tokens_out_counter = _meter.create_counter(
    "enzo.tokens.output", description="Output tokens by model/feature/user"
)
_cost_counter = _meter.create_counter(
    "enzo.cost.usd", description="Cost in USD by model/feature/user"
)


@dataclass(slots=True, frozen=True)
class Pricing:
    """USD por 1M tokens (input, output) para um modelo."""

    input_per_million: float
    output_per_million: float

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        return (
            tokens_in * self.input_per_million / 1_000_000
            + tokens_out * self.output_per_million / 1_000_000
        )


_DEFAULT_PRICING: dict[str, Pricing] = {
    "claude-sonnet-4-6": Pricing(3.0, 15.0),
    "claude-haiku-4-5": Pricing(0.8, 4.0),
    "claude-opus-4-7": Pricing(15.0, 75.0),
    "gpt-4o": Pricing(5.0, 15.0),
    "gpt-4o-mini": Pricing(0.15, 0.6),
    "gemini-1.5-pro": Pricing(1.25, 5.0),
}

_pricing: dict[str, Pricing] = dict(_DEFAULT_PRICING)
_lock = Lock()


def register_pricing(model: str, pricing: Pricing) -> None:
    """Sobrescreve pricing para um modelo (custom enterprise contracts)."""
    with _lock:
        _pricing[model] = pricing


def pricing_for(model: str) -> Pricing:
    """Retorna pricing registrado; default ``Pricing(0, 0)`` se desconhecido.

    Modelos não cadastrados rastreiam tokens mas reportam custo zero (não
    inventamos números).
    """
    return _pricing.get(model, Pricing(0.0, 0.0))


@dataclass(slots=True, frozen=True)
class CostEvent:
    """Snapshot de uma chamada faturável."""

    model: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    feature: str | None = None
    user_id: str | None = None

    @property
    def total_tokens(self) -> int:
        return self.tokens_in + self.tokens_out


@dataclass(slots=True)
class CostTracker:
    """Soma local + emissão de métricas OTel."""

    events: list[CostEvent] = field(default_factory=list)
    total_cost_usd: float = 0.0
    total_tokens_in: int = 0
    total_tokens_out: int = 0

    def record(
        self,
        *,
        model: str,
        tokens_in: int,
        tokens_out: int,
        feature: str | None = None,
        user_id: str | None = None,
        audit_log: Any | None = None,
        session_id: str | None = None,
    ) -> CostEvent:
        """Emite métricas + retorna :class:`CostEvent`."""
        cost = pricing_for(model).cost(tokens_in, tokens_out)
        event = CostEvent(
            model=model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=cost,
            feature=feature,
            user_id=user_id,
        )
        self.events.append(event)
        self.total_cost_usd += cost
        self.total_tokens_in += tokens_in
        self.total_tokens_out += tokens_out

        attrs: dict[str, str | int | float] = {"model": model}
        if feature:
            attrs["feature"] = feature
        if user_id:
            attrs["user_id"] = user_id

        _tokens_in_counter.add(tokens_in, attrs)
        _tokens_out_counter.add(tokens_out, attrs)
        _cost_counter.add(cost, attrs)

        span = trace.get_current_span()
        if span and span.is_recording():
            span.set_attribute("enzo.cost.usd", round(cost, 6))
            if feature:
                span.set_attribute("enzo.cost.feature", feature)

        if audit_log is not None and session_id is not None:
            audit_log.record(
                session_id=session_id,
                result="ok",
                user_id=user_id,
                model=model,
                cost_usd=cost,
                payload={
                    "tokens_in": tokens_in,
                    "tokens_out": tokens_out,
                    "feature": feature,
                },
            )

        return event


_default = CostTracker()


def default_tracker() -> CostTracker:
    """Singleton conveniente; aplicações podem instanciar próprios."""
    return _default
