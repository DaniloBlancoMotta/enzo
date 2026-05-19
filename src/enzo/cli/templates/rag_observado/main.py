"""Cenário rag_observado — RAG simples instrumentado com Enzo.

Executa: pergunta → mascara PII → recupera (mock estático) → chama Claude →
audit log. Todos os passos emitem spans tipados.
"""

from __future__ import annotations

import asyncio
import sys

from enzo import ObservableSkill, Platform
from enzo.compliance import mask
from enzo.core.context import EnzoSession, session_scope
from enzo.cost import default_tracker
from enzo.observability import retrieval_span
from enzo.routing.impl.anthropic_provider import AnthropicProvider

# Base de conhecimento estática — em produção, vector store real
_KB = {
    "brasil": "A capital do Brasil é Brasília. Outras grandes cidades incluem São Paulo, Rio de Janeiro e Salvador.",
    "argentina": "A capital da Argentina é Buenos Aires.",
    "frança": "A capital da França é Paris.",
}


class RagSkill(ObservableSkill):
    def __init__(self, provider: AnthropicProvider) -> None:
        self.provider = provider

    async def run(self, question: str) -> str:
        masked = mask(question)
        context = self._retrieve(masked.text)
        prompt = (
            f"Use o contexto a seguir para responder em português, brevemente.\n\n"
            f"Contexto:\n{context}\n\n"
            f"Pergunta: {masked.text}\n"
        )
        resp = await self.provider.call(prompt, model="claude-sonnet-4-6", max_tokens=128)
        default_tracker().record(
            model=resp.model,
            tokens_in=resp.tokens_in,
            tokens_out=resp.tokens_out,
            feature="rag_observado",
        )
        return resp.text

    def _retrieve(self, question: str) -> str:
        with retrieval_span(query=question, index="kb", top_k=3) as span:
            low = question.lower()
            hits = [v for k, v in _KB.items() if k in low]
            span.set_attribute("retrieval.documents.count", len(hits))
            return "\n".join(hits) if hits else "(no documents matched)"


async def amain(question: str) -> None:
    with (
        Platform(capabilities=["observability", "compliance", "routing"]),
        session_scope(EnzoSession(intent="rag_query")),
    ):
        skill = RagSkill(provider=AnthropicProvider())
        answer = await skill.run(question)
        print(answer)


def main() -> None:
    question = sys.argv[1] if len(sys.argv) > 1 else "Qual é a capital do Brasil?"
    asyncio.run(amain(question))


if __name__ == "__main__":
    main()
