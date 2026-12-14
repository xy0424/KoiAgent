"""Context state, model-facing views, and the summary model contract."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from koi_agent.llm.models import Message, ModelResponse


class ContextModel(Protocol):
    """The single non-streaming model capability required to create a summary."""

    async def achat(
        self, messages: list[Message], *, tools: list[dict[str, Any]] | None = None
    ) -> ModelResponse: ...


class ContextState(BaseModel):
    """Serializable compaction state for one conversation, independent of storage."""

    summary: str = ""
    compacted_message_count: int = Field(default=0, ge=0)

    model_config = ConfigDict(frozen=True, extra="forbid")

    @model_validator(mode="after")
    def validate_summary_coverage(self) -> ContextState:
        if bool(self.summary.strip()) != (self.compacted_message_count > 0):
            raise ValueError("A summary and a positive covered-message count must occur together.")
        return self


@dataclass(frozen=True, slots=True)
class ContextView:
    """The temporary message view sent to the model for one request."""

    messages: list[Message]
    compacted: bool = False
    tokens_before: int = 0
    tokens_after: int = 0
    summarized_messages: int = 0
