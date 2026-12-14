"""Provider-neutral events emitted by the Agent runtime."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class AgentEvent(BaseModel):
    """A streamed text fragment or Agent lifecycle event."""

    type: Literal[
        "text_delta",
        "tool_call_started",
        "tool_call_completed",
        "context_compacted",
        "retry",
        "turn_completed",
        "error",
    ]
    text: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
