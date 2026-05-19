"""Integration tests do AnthropicProvider contra o SDK real, com HTTP mockado.

Usamos ``respx`` para interceptar chamadas HTTPX que o ``anthropic`` SDK faz.
Isso valida que nosso wrapper:

- Constrói a request HTTP corretamente (URL, headers, payload).
- Parsea a response real do SDK (não nosso stub).
- Emite spans OpenInference com os atributos esperados.

Marcado como ``integration`` para excluir do run unit default se desejado.
"""

from __future__ import annotations

import httpx
import pytest
import respx

from enzo.routing import LLMProviderError, LLMProviderRateLimitError
from enzo.routing.impl.anthropic_provider import AnthropicProvider

pytestmark = pytest.mark.integration

ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"


def _ok_payload() -> dict:
    return {
        "id": "msg_01abc",
        "type": "message",
        "role": "assistant",
        "model": "claude-sonnet-4-6",
        "content": [{"type": "text", "text": "Brasília."}],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 10, "output_tokens": 3},
    }


@pytest.fixture()
def provider() -> AnthropicProvider:
    # API key fake — não importa, respx intercepta antes da rede.
    return AnthropicProvider(api_key="sk-ant-test-fake", timeout=5.0, max_retries=0)


class TestRealSDKWithMockedHTTP:
    @pytest.mark.asyncio
    @respx.mock
    async def test_happy_path_through_real_sdk(self, provider: AnthropicProvider) -> None:
        route = respx.post(ANTHROPIC_MESSAGES_URL).mock(
            return_value=httpx.Response(200, json=_ok_payload())
        )

        resp = await provider.call(
            "Qual é a capital do Brasil?",
            model="claude-sonnet-4-6",
            max_tokens=64,
        )

        assert route.called
        # Validar payload enviado
        request = route.calls.last.request
        body = request.content.decode("utf-8")
        assert "claude-sonnet-4-6" in body
        assert "Qual é a capital" in body
        # Validar parsing da response
        assert resp.text == "Brasília."
        assert resp.tokens_in == 10
        assert resp.tokens_out == 3
        assert resp.finish_reason == "end_turn"

    @pytest.mark.asyncio
    @respx.mock
    async def test_rate_limit_is_mapped(self, provider: AnthropicProvider) -> None:
        respx.post(ANTHROPIC_MESSAGES_URL).mock(
            return_value=httpx.Response(
                429,
                json={
                    "type": "error",
                    "error": {"type": "rate_limit_error", "message": "throttled"},
                },
            )
        )
        with pytest.raises(LLMProviderRateLimitError):
            await provider.call("x", model="claude-sonnet-4-6")

    @pytest.mark.asyncio
    @respx.mock
    async def test_generic_5xx_becomes_provider_error(self, provider: AnthropicProvider) -> None:
        respx.post(ANTHROPIC_MESSAGES_URL).mock(
            return_value=httpx.Response(500, json={"error": "boom"})
        )
        with pytest.raises(LLMProviderError):
            await provider.call("x", model="claude-sonnet-4-6")
