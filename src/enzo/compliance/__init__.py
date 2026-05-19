"""Compliance — PII masking, audit log imutável, retention.

Por DESIGN D-004, é parte do contrato de plataforma desde o D1, não retrofit.
PII masking aplica antes de qualquer span exportar; audit log é append-only
via triggers SQLite; retention faz TTL configurável.
"""

from __future__ import annotations

from .audit_log import AuditLog, AuditRecord
from .pii_masking import MaskResult, PIIMasker, default_patterns, mask, register_pattern
from .retention import RetentionPolicy

__all__ = [
    "AuditLog",
    "AuditRecord",
    "MaskResult",
    "PIIMasker",
    "RetentionPolicy",
    "default_patterns",
    "mask",
    "register_pattern",
]
