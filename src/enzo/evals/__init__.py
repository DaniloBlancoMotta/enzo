"""Evals — golden datasets, runner N execuções, harness com SLO em CI.

Paradigma (DEFINE_ENZO_AGENT cap.3): do assert exato à faixa de
comportamento. Cada cenário roda N vezes; pass-rate, custo e latência são
medidos contra SLOs documentados no dataset.
"""

from __future__ import annotations

from .asserts import AssertionResult, run_assert
from .golden import GoldenDataset, GoldenRunResult, RunCase, run_dataset
from .schemas import AssertSpec as AssertSpec
from .harness import HarnessReport, SLODiff, run_harness
from .schemas import CaseSpec, GoldenSpec, SLOSpec

__all__ = [
    "AssertSpec",
    "AssertionResult",
    "CaseSpec",
    "GoldenDataset",
    "GoldenRunResult",
    "GoldenSpec",
    "HarnessReport",
    "RunCase",
    "SLODiff",
    "SLOSpec",
    "run_assert",
    "run_dataset",
    "run_harness",
]
