"""Cost — tracking de tokens e dólares dimensionado por request/user/feature/model.

OpenTelemetry metrics são o transport; backends consomem agregando as
dimensões. Pricing tables internas (USD por 1M tokens) podem ser
sobrescritas pela aplicação via :func:`register_pricing`.
"""

from __future__ import annotations

from .tracker import (
    CostEvent,
    CostTracker,
    Pricing,
    default_tracker,
    register_pricing,
)

__all__ = [
    "CostEvent",
    "CostTracker",
    "Pricing",
    "default_tracker",
    "register_pricing",
]
