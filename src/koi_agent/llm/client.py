"""The sole LLM entry point used by the future agent runtime."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from typing import Any

from .config import LLMConfig
from .models import Message, ModelResponse, StreamEvent
from .providers.base import Provider
from .providers.registry import create_provider


class LLMClient:
    """Facade that exposes one stable API despite provider differences."""

    def __init__(self, config: LLMConfig, *, provider: Provider | None = None) -> None:
        self.config = config
        self._provider = provider or create_provider(config)

    def chat(self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None) -> ModelResponse:
        return self._provider.chat(messages, tools=tools)

    async def achat(self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None) -> ModelResponse:
        return await self._provider.achat(messages, tools=tools)

    def stream(self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None) -> Iterator[StreamEvent]:
        return self._provider.stream(messages, tools=tools)

    def astream(self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None) -> AsyncIterator[StreamEvent]:
        return self._provider.astream(messages, tools=tools)
