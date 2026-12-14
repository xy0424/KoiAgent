"""One controlled location for provider selection and optional imports."""

from __future__ import annotations

from ..config import LLMConfig
from .base import Provider


def create_provider(config: LLMConfig) -> Provider:
    """Create exactly one configured adapter; SDK imports remain lazy."""
    if config.provider in {"openai", "deepseek"}:
        from .openai_compatible import OpenAICompatibleProvider

        return OpenAICompatibleProvider(config)
    if config.provider == "anthropic":
        from .anthropic import AnthropicProvider

        return AnthropicProvider(config)
    raise ValueError(f"Unsupported provider: {config.provider}")
