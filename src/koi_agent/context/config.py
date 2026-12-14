"""Context limits and loading of the optional TOML context section."""

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class ContextConfig(BaseModel):
    """Immutable limits for the model-facing view of one conversation."""

    enabled: bool = True
    context_window_tokens: int = Field(default=100_000, gt=0)
    compact_threshold: float = Field(default=0.8, gt=0.0, le=1.0)
    keep_recent_tokens: int = Field(default=20_000, gt=0)

    model_config = ConfigDict(frozen=True)

    @property
    def compact_at_tokens(self) -> int:
        """Return the token estimate at which summary compaction begins."""
        return int(self.context_window_tokens * self.compact_threshold)


def load_context_config(path: Path) -> ContextConfig:
    """Read the optional `[context]` section of the application TOML configuration."""
    try:
        with path.open("rb") as config_file:
            document = tomllib.load(config_file)
    except FileNotFoundError as exc:
        raise ValueError(f"Configuration file does not exist: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Invalid TOML in configuration file {path}: {exc}") from exc

    section = document.get("context", {})
    if not isinstance(section, dict):
        raise ValueError("[context] must be a TOML table.")  # noqa: TRY004
    return ContextConfig.model_validate(section)
