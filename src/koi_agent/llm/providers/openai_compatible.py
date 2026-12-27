"""Adapter for the OpenAI Chat Completions protocol and compatible services."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterator
from typing import Any

from ..config import LLMConfig
from ..models import FinishReason, Message, ModelResponse, StreamEvent, ToolCall
from .base import Provider


class OpenAICompatibleProvider(Provider):
    """Provider shared by OpenAI and DeepSeek, which use the same wire protocol."""

    def __init__(self, config: LLMConfig, *, client: Any = None, async_client: Any = None) -> None:
        self._config = config
        if client is not None or async_client is not None:
            self._client, self._async_client = client, async_client
            return
        try:
            from openai import AsyncOpenAI, OpenAI
        except ImportError as exc:
            raise RuntimeError("Install the OpenAI adapter: uv sync --extra openai") from exc
        options: dict[str, Any] = {
            "api_key": config.api_key.get_secret_value(),
            "timeout": config.timeout_seconds,
            "max_retries": config.max_retries,
        }
        if config.base_url:
            options["base_url"] = config.base_url
        self._client, self._async_client = OpenAI(**options), AsyncOpenAI(**options)

    def _request_options(self, messages: list[Message], tools: list[dict[str, Any]] | None) -> dict[str, Any]:
        options: dict[str, Any] = {"model": self._config.model, "messages": self._wire_messages(messages)}
        if tools:
            options["tools"] = tools
        if self._config.temperature is not None:
            options["temperature"] = self._config.temperature
        if self._config.max_tokens is not None:
            options["max_tokens"] = self._config.max_tokens
        if self._config.extra_body:
            options["extra_body"] = dict(self._config.extra_body)
        return options

    def _stream_request_options(
        self, messages: list[Message], tools: list[dict[str, Any]] | None
    ) -> dict[str, Any]:
        """Build a streaming request that asks OpenAI-compatible APIs for usage."""
        return self._request_options(messages, tools) | {
            "stream": True,
            "stream_options": {"include_usage": True},
        }

    @staticmethod
    def _wire_messages(messages: list[Message]) -> list[dict[str, Any]]:
        wire: list[dict[str, Any]] = []
        for message in messages:
            item: dict[str, Any] = {"role": message.role, "content": message.content}
            if message.role == "assistant" and message.tool_calls:
                item["tool_calls"] = [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {"name": call.name, "arguments": json.dumps(call.arguments)},
                    }
                    for call in message.tool_calls
                ]
            if message.role == "tool":
                item["tool_call_id"] = message.tool_call_id
            wire.append(item)
        return wire

    @staticmethod
    def _finish_reason(value: str | None, has_tools: bool) -> FinishReason:
        if has_tools or value == "tool_calls":
            return FinishReason.TOOL_CALLS
        return {
            "stop": FinishReason.STOP,
            "length": FinishReason.LENGTH,
            "content_filter": FinishReason.CONTENT_FILTER,
        }.get(value or "", FinishReason.UNKNOWN)

    @staticmethod
    def _tool_calls(raw_calls: Any) -> list[ToolCall]:
        result: list[ToolCall] = []
        for raw in raw_calls or []:
            function = getattr(raw, "function", None)
            arguments = getattr(function, "arguments", "{}")
            try:
                decoded = json.loads(arguments) if isinstance(arguments, str) else arguments
            except json.JSONDecodeError:
                decoded = {}
            result.append(
                ToolCall(
                    id=getattr(raw, "id", ""),
                    name=getattr(function, "name", ""),
                    arguments=decoded if isinstance(decoded, dict) else {},
                )
            )
        return result

    @staticmethod
    def _usage(raw: Any) -> dict[str, int] | None:
        usage = getattr(raw, "usage", None)
        if usage is None:
            return None
        input_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        output_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        total_tokens = int(getattr(usage, "total_tokens", 0) or 0)
        details = getattr(usage, "prompt_tokens_details", None)
        cached_tokens = int(
            (getattr(details, "cached_tokens", 0) if details else 0)
            or getattr(usage, "prompt_cache_hit_tokens", 0)
            or 0
        )
        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            # prompt_tokens already includes cached input in the OpenAI-compatible API.
            "context_tokens": input_tokens + output_tokens,
            "cache_read_tokens": cached_tokens,
        }

    @staticmethod
    def _stream_tool_calls(parts: dict[int, dict[str, str]]) -> list[ToolCall]:
        """Reassemble OpenAI-compatible partial tool-call deltas after streaming."""
        calls: list[ToolCall] = []
        for part in (parts[index] for index in sorted(parts)):
            try:
                arguments = json.loads(part["arguments"] or "{}")
            except json.JSONDecodeError:
                arguments = {}
            calls.append(
                ToolCall(
                    id=part["id"],
                    name=part["name"],
                    arguments=arguments if isinstance(arguments, dict) else {},
                )
            )
        return calls

    def _response(self, raw: Any) -> ModelResponse:
        choice = raw.choices[0]
        calls = self._tool_calls(getattr(choice.message, "tool_calls", None))
        return ModelResponse(
            text=choice.message.content or "",
            model=getattr(raw, "model", self._config.model),
            finish_reason=self._finish_reason(choice.finish_reason, bool(calls)),
            tool_calls=calls,
            usage=self._usage(raw),
        )

    def chat(self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None) -> ModelResponse:
        return self._response(self._client.chat.completions.create(**self._request_options(messages, tools)))

    async def achat(self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None) -> ModelResponse:
        raw = await self._async_client.chat.completions.create(**self._request_options(messages, tools))
        return self._response(raw)

    def stream(self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None) -> Iterator[StreamEvent]:
        request = self._stream_request_options(messages, tools)
        text, finish, usage, tool_parts = "", None, None, {}
        for chunk in self._client.chat.completions.create(**request):
            usage = self._usage(chunk) or usage
            if not chunk.choices:
                continue
            choice = chunk.choices[0]
            finish = choice.finish_reason or finish
            delta = choice.delta.content or ""
            text += delta
            for call in choice.delta.tool_calls or []:
                index = getattr(call, "index", len(tool_parts))
                part = tool_parts.setdefault(index, {"id": "", "name": "", "arguments": ""})
                part["id"] = getattr(call, "id", None) or part["id"]
                function = getattr(call, "function", None)
                part["name"] = getattr(function, "name", None) or part["name"]
                part["arguments"] += getattr(function, "arguments", None) or ""
            if delta:
                yield StreamEvent(text_delta=delta)
        calls = self._stream_tool_calls(tool_parts)
        yield StreamEvent(response=ModelResponse(text=text, model=self._config.model, finish_reason=self._finish_reason(finish, bool(calls)), tool_calls=calls, usage=usage))

    async def astream(self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None) -> AsyncIterator[StreamEvent]:
        request = self._stream_request_options(messages, tools)
        stream = await self._async_client.chat.completions.create(**request)
        text, finish, usage, tool_parts = "", None, None, {}
        async for chunk in stream:
            usage = self._usage(chunk) or usage
            if not chunk.choices:
                continue
            choice = chunk.choices[0]
            finish = choice.finish_reason or finish
            delta = choice.delta.content or ""
            text += delta
            for call in choice.delta.tool_calls or []:
                index = getattr(call, "index", len(tool_parts))
                part = tool_parts.setdefault(index, {"id": "", "name": "", "arguments": ""})
                part["id"] = getattr(call, "id", None) or part["id"]
                function = getattr(call, "function", None)
                part["name"] = getattr(function, "name", None) or part["name"]
                part["arguments"] += getattr(function, "arguments", None) or ""
            if delta:
                yield StreamEvent(text_delta=delta)
        calls = self._stream_tool_calls(tool_parts)
        yield StreamEvent(response=ModelResponse(text=text, model=self._config.model, finish_reason=self._finish_reason(finish, bool(calls)), tool_calls=calls, usage=usage))
