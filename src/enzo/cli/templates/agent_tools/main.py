"""Cenário agent_tools — agente com tool use + audit log de decisões.

Demonstra:
- Skill com tool calls (calculadora simples)
- Guardrails para escalonamento
- Audit log de cada decisão
"""

from __future__ import annotations

import asyncio
import sys

from enzo import ObservableSkill, Platform
from enzo.compliance import AuditLog
from enzo.core.context import EnzoSession, session_scope
from enzo.guardrails import Action, Rule, RuleEngine, detect_escalation
from enzo.guardrails.rules import keyword_trigger
from enzo.observability import tool_call_span
from enzo.routing.impl.anthropic_provider import AnthropicProvider


def calculator(expression: str) -> str:
    """Tool: avaliação aritmética segura (sem eval())."""
    with tool_call_span(tool_name="calculator", parameters={"expression": expression}):
        allowed = set("0123456789+-*/(). ")
        if not all(c in allowed for c in expression):
            return "error: invalid characters"
        try:
            # nosec — sandbox restrito acima
            return str(eval(expression, {"__builtins__": {}}, {}))
        except Exception as exc:
            return f"error: {exc}"


class AgentSkill(ObservableSkill):
    def __init__(self, provider: AnthropicProvider, audit: AuditLog) -> None:
        self.provider = provider
        self.audit = audit
        self.rules = RuleEngine().add(
            Rule(
                name="explicit-cancel",
                trigger=keyword_trigger("cancelar conta", "cancelamento"),
                action=Action(name="escalate"),
            )
        )

    async def run(self, question: str, history: list[str] | None = None) -> str:
        history = history or []
        # Guardrails first
        decision = self.rules.evaluate(question)
        signals = detect_escalation(current_message=question, history=history)
        if decision.matched or any(s.should_escalate for s in signals):
            from enzo.core.context import current_session

            sess = current_session()
            self.audit.record(
                session_id=sess.id if sess else "anon",
                result="escalated",
                intent="user_query",
                decision=decision.action or "auto_escalate",
                safety_trigger=(decision.rule_name or (signals[0].kind if signals else "unknown")),
            )
            return "[handoff] Transferindo para um atendente humano agora."

        # Otherwise, normal LLM call with tools
        resp = await self.provider.call(
            question,
            model="claude-sonnet-4-6",
            max_tokens=256,
            tools=[
                {
                    "name": "calculator",
                    "description": "Avalia expressão aritmética simples.",
                    "input_schema": {
                        "type": "object",
                        "properties": {"expression": {"type": "string"}},
                        "required": ["expression"],
                    },
                }
            ],
        )
        # Caso o modelo decida chamar a tool, executamos localmente.
        if resp.tool_calls:
            for tc in resp.tool_calls:
                if tc.get("name") == "calculator":
                    expr = tc.get("input", {}).get("expression", "")
                    return f"resultado: {calculator(expr)}"
        return resp.text


async def amain(question: str) -> None:
    with (
        Platform(capabilities=["observability", "compliance", "routing", "guardrails"]) as p,
        session_scope(EnzoSession(intent="agent_query")),
    ):
        audit = p.audit_log
        assert audit is not None, "compliance capability must be enabled"
        skill = AgentSkill(provider=AnthropicProvider(), audit=audit)  # type: ignore[arg-type]
        print(await skill.run(question))


def main() -> None:
    q = sys.argv[1] if len(sys.argv) > 1 else "Quanto é 7 * 6?"
    asyncio.run(amain(q))


if __name__ == "__main__":
    main()
