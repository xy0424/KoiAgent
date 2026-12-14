"""Stable, provider-neutral values used by the agent and LLM adapters."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class FinishReason(StrEnum):
    STOP = "stop"
    TOOL_CALLS = "tool_calls"
    LENGTH = "length"
    CONTENT_FILTER = "content_filter"
    UNKNOWN = "unknown"


class ToolCall(BaseModel):
    """A model-requested tool invocation with decoded arguments."""

    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class Message(BaseModel):
    """A conversation message independent of a vendor wire format."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_call_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def system(cls, content: str) -> Message:
        return cls(role="system", content=content)

    @classmethod
    def user(cls, content: str) -> Message:
        return cls(role="user", content=content)


class ModelResponse(BaseModel):
    """The complete result of one model turn."""

    text: str = ""
    model: str
    finish_reason: FinishReason = FinishReason.UNKNOWN
    tool_calls: list[ToolCall] = Field(default_factory=list)
    usage: Mapping[str, int] | None = None

    def as_assistant_message(self) -> Message:
        return Message(role="assistant", content=self.text, tool_calls=self.tool_calls)


class StreamEvent(BaseModel):
    """One normalized streaming event; the final event carries the response."""

    text_delta: str = ""
    response: ModelResponse | None = None
