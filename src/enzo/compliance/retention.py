"""TTL retention policy para audit log.

Mantém registros por ``ENZO_RETENTION_DAYS`` (default 30). A poda é executada
manualmente via :meth:`RetentionPolicy.prune_now` ou agendada externamente
(cron / systemd timer / GitHub Actions).
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from .audit_log import AuditLog

_LOG = logging.getLogger("enzo.compliance.retention")


def _default_days() -> int:
    raw = os.environ.get("ENZO_RETENTION_DAYS")
    if raw is None:
        return 30
    try:
        value = int(raw)
        return value if value > 0 else 30
    except ValueError:
        _LOG.warning("invalid ENZO_RETENTION_DAYS=%r; using 30", raw)
        return 30


@dataclass(slots=True)
class RetentionPolicy:
    """Política de retenção do audit log."""

    audit_log: AuditLog
    days: int = -1  # -1 → resolver via env no construtor

    def __post_init__(self) -> None:
        if self.days < 0:
            self.days = _default_days()

    @property
    def cutoff(self) -> datetime:
        return datetime.now(UTC) - timedelta(days=self.days)

    def prune_now(self) -> int:
        """Remove registros mais antigos que ``cutoff``. Retorna quantos foram apagados."""
        deleted = self.audit_log._prune_older_than(self.cutoff.isoformat())
        return deleted
