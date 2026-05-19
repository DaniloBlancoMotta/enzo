"""Hierarquia de erros do Enzo.

Todo erro lançado pelo Enzo herda de :class:`EnzoError`. Errors específicos
ficam em submódulos próximos do ponto de uso (e.g. ``LLMProviderTimeoutError``
em ``enzo.routing.adapter``), mas todos sobem para este pai comum.
"""

from __future__ import annotations


class EnzoError(Exception):
    """Raiz da hierarquia. Capture isto para pegar qualquer erro do Enzo."""


class ObservableSkillContractError(EnzoError, TypeError):
    """Skill não cumpriu o contrato ``ObservableSkill``.

    Levantada em ``__init_subclass__`` quando uma subclasse de ``ObservableSkill``
    não implementa ``run()`` — falha no momento da definição da classe.
    """


class OverheadBudgetExceededError(EnzoError, AssertionError):
    """O orçamento de overhead (platform tax) foi ultrapassado em CI.

    Não deve ser levantada em produção; é exclusiva do harness de overhead em
    ``tests/overhead/``.
    """


class RegistryError(EnzoError):
    """Adapter ausente ou duplicado no registry."""
