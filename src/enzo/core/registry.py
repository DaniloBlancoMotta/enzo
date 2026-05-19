"""Registry leve para adapters por capability.

Por DESIGN D-003, apenas três capabilities têm adapter formal no MVP:

- ``llm_provider`` (``enzo.routing.adapter.LLMProvider``)
- ``observability_backend`` (``enzo.observability.adapter.ObservabilityBackend``)
- ``compliance_engine`` (``enzo.compliance``)

Outras capabilities expõem implementação direta — sem registry. Quando demanda
real surgir, abrem-se RFCs (ver ``CONTRIBUTING.md``).

O registry tem três modos de uso:

1. **Manual** — código de aplicação chama :meth:`register` explicitamente.
2. **Entry points** — pacotes externos declaram ``enzo.<capability>`` em
   ``pyproject.toml``; Enzo descobre via :mod:`importlib.metadata`.
3. **Default** — quando a aplicação não escolhe, Enzo aponta para o default
   conhecido (ex: ``anthropic`` em ``llm_provider``).
"""

from __future__ import annotations

from collections import defaultdict
from importlib.metadata import entry_points
from typing import Any, ClassVar, Generic, TypeVar

from .exceptions import RegistryError

T = TypeVar("T")


class Registry(Generic[T]):
    """Registry tipado por capability.

    >>> reg: Registry[LLMProvider] = Registry("llm_provider")
    >>> reg.register("anthropic", AnthropicProvider)
    >>> reg.get("anthropic")  # → AnthropicProvider
    """

    _instances: ClassVar[dict[str, Registry[Any]]] = {}

    def __init__(self, capability: str) -> None:
        self.capability = capability
        self._items: dict[str, type[T]] = {}
        self._defaults: dict[str, str] = {
            "llm_provider": "anthropic",
            "observability_backend": "otlp",
        }

    @classmethod
    def for_capability(cls, capability: str) -> Registry[Any]:
        """Singleton por capability."""
        if capability not in cls._instances:
            cls._instances[capability] = Registry(capability)
        return cls._instances[capability]

    def register(self, name: str, impl: type[T]) -> None:
        if name in self._items:
            raise RegistryError(
                f"adapter '{name}' already registered for capability '{self.capability}'"
            )
        self._items[name] = impl

    def get(self, name: str | None = None) -> type[T]:
        target = name or self._defaults.get(self.capability)
        if target is None:
            raise RegistryError(f"no name given and no default for capability '{self.capability}'")
        if target not in self._items:
            raise RegistryError(
                f"adapter '{target}' not found for capability '{self.capability}'."
                f" Registered: {sorted(self._items)}"
            )
        return self._items[target]

    def names(self) -> list[str]:
        return sorted(self._items)

    def discover_entry_points(self) -> None:
        """Carrega adapters declarados em ``[project.entry-points."enzo.<cap>"]``."""
        group = f"enzo.{self.capability}"
        eps = entry_points(group=group)
        for ep in eps:
            if ep.name in self._items:
                continue  # já registrado manualmente; manual ganha
            self._items[ep.name] = ep.load()


def _capability_registry_snapshot() -> dict[str, list[str]]:
    """Útil para o CLI ``enzo diagnose``."""
    return {
        cap: defaultdict(list, {"impls": reg.names()})["impls"]
        for cap, reg in Registry._instances.items()
    }
