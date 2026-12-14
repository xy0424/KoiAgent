"""Project-scoped Markdown memory directory modeled after Claude Code's memdir."""

from __future__ import annotations

import hashlib
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path

from .scan import ENTRYPOINT_NAME

logger = logging.getLogger(__name__)

MAX_ENTRYPOINT_LINES = 200
MAX_ENTRYPOINT_BYTES = 25_000

_DEFAULT_PROJECTS_ROOT = Path.home() / ".koi_agent" / "projects"
_PROJECTS_ROOT_ENV = "KOI_AGENT_PROJECTS_ROOT"
_UNSAFE_PATH_CHARS = re.compile(r"[^A-Za-z0-9_-]")
_MAX_SANITIZED_LEN = 180


def _default_projects_root() -> Path:
    override = os.environ.get(_PROJECTS_ROOT_ENV)
    if override and override.strip():
        return Path(override).expanduser()
    return _DEFAULT_PROJECTS_ROOT


@dataclass(frozen=True)
class EntrypointTruncation:
    content: str
    line_count: int
    byte_count: int
    was_line_truncated: bool
    was_byte_truncated: bool


def sanitize_project_path(workspace: Path | str) -> str:
    """Convert an absolute workspace path into a safe single directory name."""
    resolved = str(Path(workspace).resolve())
    sanitized = _UNSAFE_PATH_CHARS.sub("-", resolved)
    if len(sanitized) <= _MAX_SANITIZED_LEN:
        return sanitized
    digest = hashlib.sha256(resolved.encode("utf-8")).hexdigest()[:8]
    return f"{sanitized[:_MAX_SANITIZED_LEN]}-{digest}"


def get_project_memory_dir(
    workspace: Path | str,
    *,
    projects_root: Path | None = None,
) -> Path:
    """Return `~/.koi_agent/projects/<sanitized-workspace>/memory`."""
    root = _default_projects_root() if projects_root is None else projects_root
    return (root / sanitize_project_path(workspace) / "memory").resolve()


def get_project_sessions_dir(
    workspace: Path | str,
    *,
    projects_root: Path | None = None,
) -> Path:
    """Return `~/.koi_agent/projects/<sanitized-workspace>/sessions`."""
    root = _default_projects_root() if projects_root is None else projects_root
    return (root / sanitize_project_path(workspace) / "sessions").resolve()


def ensure_memory_dir_exists(memory_dir: Path) -> bool:
    """Ensure the project memory directory exists; never raises on I/O failure."""
    try:
        memory_dir.mkdir(parents=True, exist_ok=True)
        return True
    except OSError:
        logger.debug("Failed to create memory directory: %s", memory_dir, exc_info=True)
        return False


def _truncate_utf8_bytes(text: str, max_bytes: int) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    cut = encoded[:max_bytes].decode("utf-8", errors="ignore")
    last_newline = cut.rfind("\n")
    return cut[:last_newline] if last_newline > 0 else cut


def truncate_entrypoint_content(raw: str) -> EntrypointTruncation:
    """Apply CC-style dual caps (200 lines / 25,000 UTF-8 bytes) to MEMORY.md."""
    trimmed = raw.strip()
    if not trimmed:
        return EntrypointTruncation("", 0, 0, False, False)

    lines = trimmed.splitlines()
    line_count = len(lines)
    byte_count = len(trimmed.encode("utf-8"))
    was_line_truncated = line_count > MAX_ENTRYPOINT_LINES
    was_byte_truncated = byte_count > MAX_ENTRYPOINT_BYTES

    if not was_line_truncated and not was_byte_truncated:
        return EntrypointTruncation(trimmed, line_count, byte_count, False, False)

    truncated = "\n".join(lines[:MAX_ENTRYPOINT_LINES]) if was_line_truncated else trimmed
    if len(truncated.encode("utf-8")) > MAX_ENTRYPOINT_BYTES:
        truncated = _truncate_utf8_bytes(truncated, MAX_ENTRYPOINT_BYTES)

    reasons: list[str] = []
    if was_line_truncated:
        reasons.append(f"{line_count} lines (limit: {MAX_ENTRYPOINT_LINES})")
    if was_byte_truncated:
        reasons.append(f"{byte_count} bytes (limit: {MAX_ENTRYPOINT_BYTES})")
    reason_text = " and ".join(reasons)

    warning = (
        f"\n\n> WARNING: {ENTRYPOINT_NAME} is {reason_text}. "
        "Only part of it was loaded. Keep MEMORY.md as a concise index of one-line pointers, "
        "and move detailed notes into separate topic .md files."
    )
    return EntrypointTruncation(
        content=truncated + warning,
        line_count=line_count,
        byte_count=byte_count,
        was_line_truncated=was_line_truncated,
        was_byte_truncated=was_byte_truncated,
    )


def load_memory_entrypoint(memory_dir: Path) -> EntrypointTruncation | None:
    """Read and truncate MEMORY.md from `memory_dir`, returning None if absent/empty."""
    entrypoint = memory_dir / ENTRYPOINT_NAME
    if not entrypoint.is_file():
        return None
    try:
        raw = entrypoint.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        logger.debug("Failed to read memory entrypoint: %s", entrypoint, exc_info=True)
        return None
    result = truncate_entrypoint_content(raw)
    return result if result.content else None


def build_memory_prompt(memory_dir: Path) -> str:
    """Build the frozen `<auto_memory>` system-prompt block for a session."""
    normalized_dir = memory_dir.resolve().as_posix()
    entrypoint = load_memory_entrypoint(memory_dir)
    index_block = (
        entrypoint.content
        if entrypoint is not None
        else f"({ENTRYPOINT_NAME} is currently empty — no memories saved yet.)"
    )
    return (
        "<auto_memory>\n"
        f"You have a persistent, file-based memory directory at `{normalized_dir}`.\n"
        "This directory already exists — read or write files inside it directly using "
        "`read`, `write`, `edit`, `ls`, and `grep` (do not run mkdir or check if the directory exists).\n\n"
        "## How to organize memories\n"
        f"- `{ENTRYPOINT_NAME}` is an index ONLY (one concise bullet per file, <= 150 chars, "
        "e.g. `- [Title](topic_file.md) — short hook`). Never write detailed content directly into MEMORY.md.\n"
        "- Store each memory in its own `.md` file inside the memory directory with YAML frontmatter:\n"
        "  ---\n"
        "  name: <short memory name>\n"
        "  description: <one-line concrete description for deciding relevance>\n"
        "  type: user | feedback | project\n"
        "  ---\n"
        "  <memory body — include Why and How to apply when relevant>\n"
        "- Update an existing topic file in place with `edit` instead of creating duplicates.\n\n"
        "## What to save (and what NOT to save)\n"
        "- `user`: User's role, technical background, communication/coding preferences.\n"
        "- `feedback`: Corrections or confirmed rules from the user (what to do/avoid and why).\n"
        "- `project`: Non-obvious project goals, milestones, constraints, or decisions (convert relative dates to absolute dates).\n"
        "- DO NOT save code architecture, file paths, git history, or debugging steps that can be derived from the repo.\n\n"
        "## Before recommending from memory\n"
        "A memory that names a specific file, function, or flag is a claim that it existed when written. "
        "Before recommending or acting on it:\n"
        "- If it names a file path: check that the file exists.\n"
        "- If it names a function or flag: grep for it.\n"
        "- If a memory turns out to be outdated, update or remove it.\n\n"
        f"## Current `{ENTRYPOINT_NAME}` index (frozen snapshot for this session)\n"
        f"{index_block}\n"
        "</auto_memory>"
    )
