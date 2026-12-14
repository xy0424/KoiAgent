"""Core contracts shared by all local coding tools."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field


class ToolArgs(BaseModel):
    """Base schema for tool arguments: reject unknown keys while allowing safe coercion."""

    model_config = ConfigDict(extra="forbid")


class ToolResult(BaseModel):
    """Normalized result returned to the ReAct loop after one tool call."""

    content: str
    is_error: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class Tool(ABC):
    """A local capability that can be described to, and invoked by, an LLM."""

    name: ClassVar[str]
    description: ClassVar[str]
    args_model: ClassVar[type[BaseModel]]
    timeout_seconds: ClassVar[float | None] = None
    is_parallel_safe: ClassVar[bool] = False
    prompt_snippet: ClassVar[str] = ""
    prompt_guidelines: ClassVar[tuple[str, ...]] = ()

    def schema(self) -> dict[str, Any]:
        """Return the provider-neutral OpenAI function-tool schema."""
        parameters = self.args_model.model_json_schema()
        parameters.pop("title", None)
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": parameters,
            },
        }

    @abstractmethod
    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        """Execute one validated tool call without raising expected user errors."""
