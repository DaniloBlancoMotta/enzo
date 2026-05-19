"""Testes para enzo.core.registry."""

from __future__ import annotations

import pytest

from enzo.core.exceptions import RegistryError
from enzo.core.registry import Registry


class DummyAdapter:
    pass


class AnotherAdapter:
    pass


class TestRegistry:
    def test_register_and_get(self) -> None:
        reg: Registry[DummyAdapter] = Registry("test_cap")
        reg.register("dummy", DummyAdapter)
        assert reg.get("dummy") is DummyAdapter

    def test_duplicate_register_raises(self) -> None:
        reg: Registry[DummyAdapter] = Registry("test_dup")
        reg.register("dummy", DummyAdapter)
        with pytest.raises(RegistryError, match="already registered"):
            reg.register("dummy", DummyAdapter)

    def test_get_unknown_raises(self) -> None:
        reg: Registry[DummyAdapter] = Registry("test_unknown")
        with pytest.raises(RegistryError, match="not found"):
            reg.get("nonexistent")

    def test_get_none_without_default_raises(self) -> None:
        reg: Registry[DummyAdapter] = Registry("custom_cap")
        with pytest.raises(RegistryError, match="no name given"):
            reg.get()

    def test_get_default_for_known_capability(self) -> None:
        reg: Registry[DummyAdapter] = Registry("llm_provider")
        reg.register("anthropic", DummyAdapter)
        assert reg.get() is DummyAdapter

    def test_names_sorted(self) -> None:
        reg: Registry[DummyAdapter] = Registry("test_names")
        reg.register("bravo", DummyAdapter)
        reg.register("alpha", AnotherAdapter)
        assert reg.names() == ["alpha", "bravo"]

    def test_for_capability_singleton(self) -> None:
        old_instances = dict(Registry._instances)
        try:
            Registry._instances.pop("test_singleton", None)
            r1 = Registry.for_capability("test_singleton")
            r2 = Registry.for_capability("test_singleton")
            assert r1 is r2
        finally:
            Registry._instances.clear()
            Registry._instances.update(old_instances)

    def test_discover_entry_points_no_crash(self) -> None:
        reg: Registry[DummyAdapter] = Registry("test_ep")
        reg.discover_entry_points()
        assert isinstance(reg.names(), list)
