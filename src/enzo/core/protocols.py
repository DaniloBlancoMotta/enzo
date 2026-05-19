"""Protocolos compartilhados entre módulos Enzo."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class AuditLogProtocol(Protocol):
    """Interface mínima do audit log consumida por Platform e outros módulos."""

    def record(
        self,
        *,
        session_id: str,
        result: str,
        intent: str | None = ...,
        decision: str | None = ...,
        user_id: str | None = ...,
        model: str | None = ...,
        model_version: str | None = ...,
        cost_usd: float | None = ...,
        latency_ms: int | None = ...,
        safety_trigger: str | None = ...,
        payload: dict[str, Any] | None = ...,
    ) -> str: ...

    def close(self) -> None: ...
