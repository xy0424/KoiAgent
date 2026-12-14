"""Adapter for Anthropic's Messages API."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from typing import Any

from ..config import LLMConfig
from ..models import FinishReason, Message, ModelResponse, StreamEvent, ToolCall
from .base import Provider


class AnthropicProvider(Provider):
    """Translates neutral messages and OpenAI-shaped function tools to Anthropic."""

    def __init__(self, config: LLMConfig) -> None:
        self._config = config
        try:
            import anthropic
        except ImportError as exc:
            raise RuntimeError("Install the Anthropic adapter: uv sync --extra anthropic") from exc
        options: dict[str, Any] = {
            "api_key": config.api_key.get_secret_value(),
            "timeout": config.timeout_seconds,
            "max_retries": config.max_retries,
        }
        if config.base_url:
            options["base_url"] = config.base_url
        self._client = anthropic.Anthropic(**options)
        self._async_client = anthropic.AsyncAnthropic(**options)

    @staticmethod
    def _wire_messages(messages: list[Message]) -> tuple[str | None, list[dict[str, Any]]]:
        system_parts: list[str] = []
        wire: list[dict[str, Any]] = []
        for message in messages:
            if message.role == "system":
                system_parts.append(message.content)
            elif message.role == "tool":
                tool_result: dict[str, Any] = {
                    "type": "tool_result",
                    "tool_use_id": message.tool_call_id,
                    "content": message.content,
                }
                # 针对cc可以发送 is_error这个字段
                if message.metadata.get("is_error"):
                    tool_result["is_error"] = True
                wire.append({"role": "user", "content": [tool_result]})
            elif message.role == "assistant" and message.tool_calls:
                blocks: list[dict[str, Any]] = ([{"type": "text", "text": message.content}] if message.content else [])
                blocks.extend({"type": "tool_use", "id": call.id, "name": call.name, "input": call.arguments} for call in message.tool_calls)
                wire.append({"role": "assistant", "content": blocks})
            else:
                wire.append({"role": message.role, "content": message.content})
        return "\n\n".join(system_parts) or None, wire

    @staticmethod
    def _wire_tools(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
        if not tools:
            return None
        return [
            {"name": tool["function"]["name"], "description": tool["function"].get("description", ""), "input_schema": tool["function"].get("parameters", {})}
            for tool in tools
            if tool.get("type") == "function" and "function" in tool
        ] or None

    def _request_options(self, messages: list[Message], tools: list[dict[str, Any]] | None) -> dict[str, Any]:
        system, wire_messages = self._wire_messages(messages)
        options: dict[str, Any] = {"model": self._config.model, "messages": wire_messages, "max_tokens": self._config.max_tokens or 4096}
        if system:
            options["system"] = system
        if self._config.temperature is not None:
            options["temperature"] = self._config.temperature
        if wire_tools := self._wire_tools(tools):
            options["tools"] = wire_tools
        return options

    @staticmethod
    def _response(raw: Any) -> ModelResponse:
        calls = [ToolCall(id=block.id, name=block.name, arguments=block.input) for block in raw.content if block.type == "tool_use"]
        text = "".join(block.text for block in raw.content if block.type == "text")
        reason = FinishReason.TOOL_CALLS if calls else (FinishReason.STOP if raw.stop_reason == "end_turn" else FinishReason.UNKNOWN)
        usage = getattr(raw, "usage", None)
        if usage is None:
            normalized_usage = None
        else:
            input_tokens = int(getattr(usage, "input_tokens", 0) or 0)
            output_tokens = int(getattr(usage, "output_tokens", 0) or 0)
            cache_creation = int(getattr(usage, "cache_creation_input_tokens", 0) or 0)
            cache_read = int(getattr(usage, "cache_read_input_tokens", 0) or 0)
            normalized_usage = {
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": input_tokens + output_tokens,
                "context_tokens": input_tokens + output_tokens + cache_creation + cache_read,
                "cache_creation_tokens": cache_creation,
                "cache_read_tokens": cache_read,
            }
        return ModelResponse(text=text, model=raw.model, finish_reason=reason, tool_calls=calls, usage=normalized_usage)

    def chat(self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None) -> ModelResponse:
        return self._response(self._client.messages.create(**self._request_options(messages, tools)))

    async def achat(self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None) -> ModelResponse:
        return self._response(await self._async_client.messages.create(**self._request_options(messages, tools)))

    def stream(self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None) -> Iterator[StreamEvent]:
        with self._client.messages.stream(**self._request_options(messages, tools)) as stream:
            for delta in stream.text_stream:
                yield StreamEvent(text_delta=delta)
            yield StreamEvent(response=self._response(stream.get_final_message()))

    async def astream(self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None) -> AsyncIterator[StreamEvent]:
        async with self._async_client.messages.stream(**self._request_options(messages, tools)) as stream:
            async for delta in stream.text_stream:
                yield StreamEvent(text_delta=delta)
            yield StreamEvent(response=self._response(await stream.get_final_message()))
