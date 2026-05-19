"""Testes unitários para enzo.routing (adapter, router) sem rede.

A integration com SDK real fica em tests/integration/test_anthropic_provider.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from enzo.routing import (
    LLMProvider,
    LLMProviderError,
    LLMProviderRateLimitError,
    LLMProviderTimeoutError,
    LLMResponse,
    Router,
)
from enzo.routing.impl.anthropic_provider import _to_llm_response

# ---------- Stubs ----------


class _Block:
    def __init__(self, type_: str, text: str = "", **extra: Any) -> None:
        self.type = type_
        self.text = text
        for k, v in extra.items():
            setattr(self, k, v)


class _Usage:
    def __init__(self, input_tokens: int, output_tokens: int) -> None:
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


class _RawMessage:
    def __init__(
        self,
        *,
        content: list[Any],
        usage: _Usage | None = None,
        model: str = "claude-sonnet-4-6",
        stop_reason: str = "end_turn",
    ) -> None:
        self.content = content
        self.usage = usage
        self.model = model
        self.stop_reason = stop_reason


@dataclass
class _OkProvider:
    name: str = "ok"

    async def call(self, prompt: str, **_kwargs: Any) -> LLMResponse:
        return LLMResponse(text=f"echo:{prompt}", model="m", tokens_in=1, tokens_out=2)

    async def stream(self, prompt: str, **_kwargs: Any):
        yield f"echo:{prompt}"


@dataclass
class _TimeoutProvider:
    name: str = "slow"

    async def call(self, prompt: str, **_kwargs: Any) -> LLMResponse:
        raise LLMProviderTimeoutError("simulated timeout")

    async def stream(self, prompt: str, **_kwargs: Any):  # pragma: no cover
        yield ""


@dataclass
class _RateLimitProvider:
    name: str = "throttled"

    async def call(self, prompt: str, **_kwargs: Any) -> LLMResponse:
        raise LLMProviderRateLimitError("429")

    async def stream(self, prompt: str, **_kwargs: Any):  # pragma: no cover
        yield ""


@dataclass
class _BrokenProvider:
    name: str = "broken"

    async def call(self, prompt: str, **_kwargs: Any) -> LLMResponse:
        raise LLMProviderError("auth failed")

    async def stream(self, prompt: str, **_kwargs: Any):  # pragma: no cover
        yield ""


# ---------- Protocol conformance ----------


class TestProtocol:
    def test_ok_provider_is_llmprovider(self) -> None:
        assert isinstance(_OkProvider(), LLMProvider)

    def test_stub_without_call_is_not_llmprovider(self) -> None:
        class Missing:
            name = "x"

        assert not isinstance(Missing(), LLMProvider)


# ---------- _to_llm_response ----------


class TestToLLMResponse:
    def test_concatenates_text_blocks(self) -> None:
        raw = _RawMessage(
            content=[_Block("text", "olá "), _Block("text", "mundo")],
            usage=_Usage(10, 5),
        )
        resp = _to_llm_response(raw, model="claude-sonnet-4-6")
        assert resp.text == "olá mundo"
        assert resp.tokens_in == 10
        assert resp.tokens_out == 5
        assert resp.total_tokens == 15

    def test_extracts_tool_calls(self) -> None:
        raw = _RawMessage(
            content=[
                _Block("text", "thinking..."),
                _Block("tool_use", id="t1", name="search", input={"q": "rio"}),
            ],
            usage=_Usage(0, 0),
        )
        resp = _to_llm_response(raw, model="m")
        assert len(resp.tool_calls) == 1
        assert resp.tool_calls[0]["name"] == "search"
        assert resp.tool_calls[0]["input"] == {"q": "rio"}

    def test_handles_missing_usage(self) -> None:
        raw = _RawMessage(content=[_Block("text", "hi")])
        resp = _to_llm_response(raw, model="m")
        assert resp.tokens_in == 0
        assert resp.tokens_out == 0


# ---------- Router ----------


class TestRouter:
    def test_rejects_empty_providers(self) -> None:
        with pytest.raises(ValueError, match="at least one provider"):
            Router(providers=[])

    @pytest.mark.asyncio
    async def test_calls_primary_when_ok(self) -> None:
        router = Router(providers=[_OkProvider()])
        resp = await router.call("ping", model="m")
        assert resp.text == "echo:ping"

    @pytest.mark.asyncio
    async def test_falls_back_on_timeout(self) -> None:
        ok = _OkProvider(name="fallback-ok")
        router = Router(providers=[_TimeoutProvider(), ok])
        resp = await router.call("ping", model="m")
        assert resp.text == "echo:ping"

    @pytest.mark.asyncio
    async def test_falls_back_on_rate_limit(self) -> None:
        router = Router(providers=[_RateLimitProvider(), _OkProvider()])
        resp = await router.call("ping", model="m")
        assert "echo:ping" in resp.text

    @pytest.mark.asyncio
    async def test_does_not_fall_back_on_non_retryable(self) -> None:
        router = Router(providers=[_BrokenProvider(), _OkProvider()])
        with pytest.raises(LLMProviderError, match="auth failed"):
            await router.call("ping", model="m")

    @pytest.mark.asyncio
    async def test_raises_last_error_when_all_fail(self) -> None:
        router = Router(providers=[_TimeoutProvider(), _RateLimitProvider()])
        with pytest.raises(LLMProviderRateLimitError):
            await router.call("ping", model="m")

    @pytest.mark.asyncio
    async def test_stream_uses_primary_only(self) -> None:
        router = Router(providers=[_OkProvider()])
        chunks = [c async for c in router.stream("ping", model="m")]
        assert chunks == ["echo:ping"]

    def test_primary_property(self) -> None:
        a, b = _OkProvider(name="a"), _OkProvider(name="b")
        router = Router(providers=[a, b])
        assert router.primary is a


# ---------- AnthropicProvider error mapping (without real SDK) ----------


class TestAnthropicErrorMapping:
    def _make_provider(self, fail_with: BaseException):
        from enzo.routing.impl.anthropic_provider import AnthropicProvider

        class _FailingMessages:
            async def create(self, **_kwargs: Any) -> Any:
                raise fail_with

        class _FailingClient:
            def __init__(self) -> None:
                self.messages = _FailingMessages()

        return AnthropicProvider(client=_FailingClient())

    @pytest.mark.asyncio
    async def test_maps_timeout(self) -> None:
        class APITimeoutError(Exception):
            pass

        provider = self._make_provider(APITimeoutError("read timed out"))
        with pytest.raises(LLMProviderTimeoutError):
            await provider.call("hi", model="m")

    @pytest.mark.asyncio
    async def test_maps_rate_limit(self) -> None:
        class RateLimitError(Exception):
            pass

        provider = self._make_provider(RateLimitError("429 quota exceeded"))
        with pytest.raises(LLMProviderRateLimitError):
            await provider.call("hi", model="m")

    @pytest.mark.asyncio
    async def test_maps_generic_exception(self) -> None:
        provider = self._make_provider(ValueError("bad payload"))
        with pytest.raises(LLMProviderError):
            await provider.call("hi", model="m")


class TestAnthropicHappyPath:
    @pytest.mark.asyncio
    async def test_call_returns_normalized_response(self) -> None:
        from enzo.routing.impl.anthropic_provider import AnthropicProvider

        captured: dict[str, Any] = {}

        class _OkMessages:
            async def create(self, **kwargs: Any) -> Any:
                captured.update(kwargs)
                return _RawMessage(
                    content=[_Block("text", "Brasília.")],
                    usage=_Usage(8, 3),
                    model="claude-sonnet-4-6",
                    stop_reason="end_turn",
                )

        class _OkClient:
            def __init__(self) -> None:
                self.messages = _OkMessages()

        provider = AnthropicProvider(client=_OkClient())
        resp = await provider.call(
            "Qual é a capital?", model="claude-sonnet-4-6", max_tokens=64, temperature=0.0
        )
        assert resp.text == "Brasília."
        assert resp.tokens_in == 8
        assert resp.tokens_out == 3
        assert resp.finish_reason == "end_turn"
        # Verifica que kwargs corretos foram repassados ao SDK
        assert captured["model"] == "claude-sonnet-4-6"
        assert captured["max_tokens"] == 64
        assert captured["messages"][0]["content"] == "Qual é a capital?"

    @pytest.mark.asyncio
    async def test_call_forwards_tools_when_given(self) -> None:
        from enzo.routing.impl.anthropic_provider import AnthropicProvider

        captured: dict[str, Any] = {}

        class _Messages:
            async def create(self, **kwargs: Any) -> Any:
                captured.update(kwargs)
                return _RawMessage(content=[_Block("text", "ok")], usage=_Usage(1, 1))

        class _Client:
            def __init__(self) -> None:
                self.messages = _Messages()

        provider = AnthropicProvider(client=_Client())
        await provider.call(
            "x",
            model="m",
            tools=[{"name": "search", "input_schema": {"type": "object"}}],
        )
        assert "tools" in captured
        assert captured["tools"][0]["name"] == "search"
