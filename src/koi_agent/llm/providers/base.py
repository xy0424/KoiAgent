"""Interfaces implemented by vendor-specific transport adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Iterator
from typing import Any

from ..models import Message, ModelResponse, StreamEvent


class Provider(ABC):
    """A provider translates neutral models to one vendor protocol."""

    @abstractmethod
    def chat(self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None) -> ModelResponse:
        """Return one complete model response."""

    @abstractmethod
    async def achat(
        self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None
    ) -> ModelResponse:
        """Asynchronously return one complete model response."""

    @abstractmethod
    def stream(
        self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None
    ) -> Iterator[StreamEvent]:
        """Yield text deltas followed by one terminal event."""

    @abstractmethod
    async def astream(
        self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None
    ) -> AsyncIterator[StreamEvent]:
        """Asynchronously yield text deltas followed by one terminal event."""
