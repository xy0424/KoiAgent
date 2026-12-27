"""Configuration owned by the LLM boundary, not by individual providers."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

ProviderName = Literal["openai", "deepseek", "anthropic"]


class LLMConfig(BaseModel):
    """Immutable settings for one model connection."""

    provider: ProviderName
    model: str = Field(min_length=1)
    api_key: SecretStr
    base_url: str | None = None
    timeout_seconds: float = Field(default=60.0, gt=0)
    max_retries: int = Field(default=2, ge=0)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, gt=0)
    extra_body: dict[str, Any] | None = None

    model_config = ConfigDict(frozen=True)

    @classmethod
    def from_environment(cls) -> LLMConfig:
        """Build settings from `CODE_AGENT_*` environment variables.

        Loading a `.env` file is deliberately left to the application entry point;
        libraries should not mutate process configuration at import time.
        """
        required = ("CODE_AGENT_PROVIDER", "CODE_AGENT_MODEL", "CODE_AGENT_API_KEY")
        missing = [name for name in required if not os.environ.get(name)]
        if missing:
            raise ValueError(f"Missing required environment variables: {', '.join(missing)}")
        values: dict[str, object] = {
            "provider": os.environ["CODE_AGENT_PROVIDER"],
            "model": os.environ["CODE_AGENT_MODEL"],
            "api_key": os.environ["CODE_AGENT_API_KEY"],
            "base_url": os.environ.get("CODE_AGENT_BASE_URL"),
        }
        if temperature := os.environ.get("CODE_AGENT_TEMPERATURE"):
            values["temperature"] = float(temperature)
        if max_tokens := os.environ.get("CODE_AGENT_MAX_TOKENS"):
            values["max_tokens"] = int(max_tokens)
        return cls.model_validate(values)


def load_llm_config(path: Path) -> LLMConfig:
    """Read and validate the `[llm]` section of an application TOML file."""
    try:
        with path.open("rb") as config_file:
            document = tomllib.load(config_file)
    except FileNotFoundError as exc:
        raise ValueError(f"Configuration file does not exist: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Invalid TOML in configuration file {path}: {exc}") from exc

    section = document.get("llm")
    if not isinstance(section, dict):
        raise ValueError("Configuration requires an [llm] section.")  # noqa: TRY004

    values: dict[str, Any] = dict(section)
    api_key = values.get("api_key")
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("[llm].api_key must contain a non-empty API key.")
    return LLMConfig.model_validate(values)


def load_memory_llm_config(path: Path) -> LLMConfig | None:
    """Read optional `[memory_llm]` section, inheriting unset connection fields from `[llm]`."""
    try:
        with path.open("rb") as config_file:
            document = tomllib.load(config_file)
    except FileNotFoundError as exc:
        raise ValueError(f"Configuration file does not exist: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Invalid TOML in configuration file {path}: {exc}") from exc

    memory_section = document.get("memory_llm")
    if memory_section is None:
        return None
    if not isinstance(memory_section, dict):
        raise ValueError("[memory_llm] section must be a TOML table.")  # noqa: TRY004

    base_section = document.get("llm")
    merged: dict[str, Any] = dict(base_section) if isinstance(base_section, dict) else {}
    merged.update(memory_section)
    api_key = merged.get("api_key")
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("[memory_llm].api_key must contain a non-empty API key.")
    return LLMConfig.model_validate(merged)
