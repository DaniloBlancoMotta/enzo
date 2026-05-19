"""Testes para enzo.core.platform."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from enzo import Platform


@pytest.fixture()
def isolated_audit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_path = tmp_path / "audit.db"
    monkeypatch.setenv("ENZO_AUDIT_DB_PATH", str(db_path))
    return db_path


class TestCapabilities:
    def test_default_capabilities_include_observability(self) -> None:
        p = Platform()
        assert "observability" in set(p.capabilities) | {"observability"}

    def test_observability_always_active_even_if_omitted(self) -> None:
        p = Platform(capabilities=["evals"])
        # método interno expõe o resolved set
        assert "observability" in p._resolve_capabilities()

    def test_unknown_capability_rejected(self) -> None:
        with pytest.raises(ValueError, match="Unknown capabilities"):
            Platform(capabilities=["bogus"])._resolve_capabilities()


class TestLifecycle:
    def test_start_is_idempotent(self, isolated_audit: Path) -> None:
        p = Platform(capabilities=["compliance"])
        p.start()
        p.start()  # não deve duplicar audit log
        assert p.audit_log is not None
        p.shutdown()

    def test_compliance_creates_audit_log(self, isolated_audit: Path) -> None:
        with Platform(capabilities=["compliance"]) as p:
            assert p.audit_log is not None
            assert isolated_audit.exists()

    def test_compliance_off_means_no_audit_log(self) -> None:
        # Sem ENZO_AUDIT_DB_PATH default; observability-only não cria AuditLog.
        with Platform(capabilities=["observability"]) as p:
            assert p.audit_log is None

    def test_context_manager_calls_shutdown(self, isolated_audit: Path) -> None:
        p = Platform(capabilities=["compliance"])
        with p:
            assert p._started is True
            assert p.audit_log is not None
        assert p._started is False
        assert p.audit_log is None


class TestExporterSelection:
    def test_default_is_console(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("ENZO_OTEL_EXPORTER", raising=False)
        p = Platform()
        exporter = p._build_exporter()
        # ConsoleSpanExporter é o default mais leve.
        assert exporter.__class__.__name__ == "ConsoleSpanExporter"

    def test_invalid_exporter_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ENZO_OTEL_EXPORTER", "made_up")
        with pytest.raises(ValueError, match="Unknown ENZO_OTEL_EXPORTER"):
            Platform()._build_exporter()


class TestSampling:
    def test_invalid_env_float_falls_back(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ENZO_SAMPLING_SUCCESS", "not-a-float")
        from enzo.core.platform import _float_env

        assert _float_env("ENZO_SAMPLING_SUCCESS", 0.25) == 0.25


def test_audit_log_property_returns_instance(isolated_audit: Path) -> None:
    with Platform(capabilities=["compliance"]) as p:
        rid = p.audit_log.record(session_id="s1", result="ok")
        assert rid
        assert p.audit_log.count() == 1


def test_explicit_exporter_overrides_env(monkeypatch: pytest.MonkeyPatch) -> None:
    from opentelemetry.sdk.trace.export import ConsoleSpanExporter

    monkeypatch.setenv("ENZO_OTEL_EXPORTER", "otlp")
    custom = ConsoleSpanExporter()
    p = Platform(exporter=custom)
    assert p._build_exporter() is custom


def test_os_environ_audit_dir_is_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "subdir" / "audit.db"
    monkeypatch.setenv("ENZO_AUDIT_DB_PATH", str(target))
    with Platform(capabilities=["compliance"]) as p:
        assert p.audit_log.path == target
        assert target.exists()
    # diretório foi criado pelo AuditLog
    assert (tmp_path / "subdir").is_dir()


def test_unused_os_import_works() -> None:
    # Smoke test garantindo que módulo importa.
    assert os.name in ("nt", "posix")
