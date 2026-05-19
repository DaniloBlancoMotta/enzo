"""Composição de capabilities — entry point do SDK.

``Platform`` é a forma esperada de inicializar Enzo numa aplicação. Em vez de
acoplar diretamente a SDKs específicas, a aplicação declara *quais
capabilities* quer e o Platform faz a configuração mínima (telemetria,
masking, audit) antes do primeiro request.

>>> platform = Platform(
...     capabilities=["observability", "evals", "routing",
...                   "guardrails", "latency", "cost", "compliance"],
... )
>>> platform.start()
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .protocols import AuditLogProtocol

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SpanExporter,
)
from opentelemetry.sdk.trace.sampling import (
    ParentBased,
    Sampler,
    TraceIdRatioBased,
)

_LOG = logging.getLogger("enzo.platform")

_KNOWN_CAPABILITIES = frozenset(
    {
        "observability",
        "evals",
        "routing",
        "guardrails",
        "latency",
        "cost",
        "compliance",
    }
)


@dataclass(slots=True)
class Platform:
    """Composição declarativa de capabilities ativas no processo.

    :param capabilities: subset de ``_KNOWN_CAPABILITIES``. Sempre inclui
        ``observability`` implicitamente (não-negociável).
    :param service_name: identificador no Resource OTel — default ``enzo``.
    :param exporter: se ``None``, decidido por ``ENZO_OTEL_EXPORTER``
        (``console`` ou ``otlp``).
    """

    capabilities: Iterable[str] = field(default_factory=lambda: ["observability"])
    service_name: str = "enzo"
    exporter: SpanExporter | None = None
    _started: bool = field(default=False, init=False, repr=False)
    _audit_log: AuditLogProtocol | None = field(default=None, init=False, repr=False)

    # ---------- lifecycle ----------

    def start(self) -> None:
        """Idempotente. Inicializa providers OTel e cria audit log se aplicável."""
        if self._started:
            return
        active = self._resolve_capabilities()
        _LOG.info("Starting Enzo platform with capabilities=%s", sorted(active))
        self._setup_tracing(active)
        self._setup_compliance(active)
        self._started = True

    def shutdown(self) -> None:
        """Fecha exporters, audit log e flushes pendentes."""
        if self._audit_log is not None:
            self._audit_log.close()
            self._audit_log = None
        provider = trace.get_tracer_provider()
        if isinstance(provider, TracerProvider):
            provider.shutdown()
        self._started = False

    def __enter__(self) -> Platform:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.shutdown()

    # ---------- helpers ----------

    def _resolve_capabilities(self) -> set[str]:
        active = set(self.capabilities) | {"observability"}
        unknown = active - _KNOWN_CAPABILITIES
        if unknown:
            raise ValueError(f"Unknown capabilities: {sorted(unknown)}")
        return active

    def _setup_tracing(self, active: set[str]) -> None:
        del active  # observability sempre ativo
        existing = trace.get_tracer_provider()
        if (
            isinstance(existing, TracerProvider)
            and existing.resource.attributes.get("service.name") == self.service_name
        ):
            return  # já configurado por outro Platform; respeitar

        resource = Resource.create({"service.name": self.service_name})
        sampler = _build_sampler()
        provider = TracerProvider(resource=resource, sampler=sampler)
        provider.add_span_processor(BatchSpanProcessor(self._build_exporter()))
        trace.set_tracer_provider(provider)

    def _build_exporter(self) -> SpanExporter:
        if self.exporter is not None:
            return self.exporter
        choice = os.environ.get("ENZO_OTEL_EXPORTER", "console").lower()
        if choice == "console":
            return ConsoleSpanExporter()
        if choice == "otlp":
            # Import lazy: pacote é opcional em ambientes sem httpx.
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,
            )

            return OTLPSpanExporter()
        raise ValueError(f"Unknown ENZO_OTEL_EXPORTER={choice!r}")

    def _setup_compliance(self, active: set[str]) -> None:
        if "compliance" not in active:
            return
        # Lazy import — compliance é stdlib, mas evitamos custo em start mínimo.
        from ..compliance.audit_log import AuditLog

        self._audit_log = AuditLog()  # inicializa schema se não existe

    @property
    def audit_log(self) -> AuditLogProtocol | None:
        """Acesso à instância de AuditLog após :meth:`start` (None se desativado)."""
        return self._audit_log


def _build_sampler() -> Sampler:
    success = _float_env("ENZO_SAMPLING_SUCCESS", 0.1)
    # ``ENZO_SAMPLING_ERROR`` é honrado pelo span processor custom em ``observability``;
    # aqui aplicamos sampling base por trace id.
    return ParentBased(root=TraceIdRatioBased(success))


def _float_env(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        _LOG.warning("Invalid float in %s=%r, using default %s", name, raw, default)
        return default
