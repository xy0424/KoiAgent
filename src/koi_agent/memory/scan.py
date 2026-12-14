"""Fast frontmatter scanning and manifest formatting for topic memory files."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

ENTRYPOINT_NAME = "MEMORY.md"
FRONTMATTER_MAX_LINES = 30
MAX_MEMORY_FILES = 200
MemoryType = Literal["user", "feedback", "project", "reference"]
MEMORY_TYPES: tuple[MemoryType, ...] = ("user", "feedback", "project", "reference")


@dataclass(frozen=True)
class MemoryHeader:
    filename: str
    file_path: Path
    mtime_seconds: float
    name: str | None
    description: str | None
    type: MemoryType | None


def parse_memory_type(raw: object) -> MemoryType | None:
    """Validate a raw frontmatter type value; gracefully degrade to None."""
    if not isinstance(raw, str):
        return None
    normalized = raw.strip()
    if normalized in MEMORY_TYPES:
        return normalized  # type: ignore[return-value]
    return None


def parse_frontmatter(head_text: str) -> dict[str, str]:
    """Parse flat `key: value` YAML frontmatter from the top of a Markdown file."""
    lines = head_text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    result: dict[str, str] = {}
    for line in lines[1:]:
        stripped = line.strip()
        if stripped == "---":
            return result
        if not stripped or stripped.startswith("#") or ":" not in line:
            continue
        key, _, value = line.partition(":")
        clean_key = key.strip()
        clean_val = value.strip()
        if len(clean_val) >= 2 and clean_val[0] == clean_val[-1] and clean_val[0] in ("'", '"'):
            clean_val = clean_val[1:-1]
        if clean_key:
            result[clean_key] = clean_val
    return {}


def _read_head_lines(path: Path, max_lines: int) -> str:
    lines: list[str] = []
    with path.open("r", encoding="utf-8-sig", errors="replace") as handle:
        for _ in range(max_lines):
            line = handle.readline()
            if not line:
                break
            lines.append(line)
    return "".join(lines)


def scan_memory_files(memory_dir: Path) -> list[MemoryHeader]:
    """Recursively scan topic `.md` files (excluding MEMORY.md), newest first (max 200)."""
    if not memory_dir.is_dir():
        return []
    headers: list[MemoryHeader] = []
    for path in memory_dir.rglob("*.md"):
        if not path.is_file() or path.name == ENTRYPOINT_NAME:
            continue
        try:
            mtime_seconds = path.stat().st_mtime
            head_text = _read_head_lines(path, FRONTMATTER_MAX_LINES)
        except OSError:
            continue
        meta = parse_frontmatter(head_text)
        headers.append(
            MemoryHeader(
                filename=path.relative_to(memory_dir).as_posix(),
                file_path=path.resolve(),
                mtime_seconds=mtime_seconds,
                name=meta.get("name") or None,
                description=meta.get("description") or None,
                type=parse_memory_type(meta.get("type")),
            )
        )
    headers.sort(key=lambda item: item.mtime_seconds, reverse=True)
    return headers[:MAX_MEMORY_FILES]


def format_memory_manifest(memories: list[MemoryHeader]) -> str:
    """Format scanned memory headers into a concise manifest for recall/extraction prompts."""
    lines: list[str] = []
    for mem in memories:
        tag = f"[{mem.type}] " if mem.type else ""
        ts = datetime.fromtimestamp(mem.mtime_seconds, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        if mem.description:
            lines.append(f"- {tag}{mem.filename} ({ts}): {mem.description}")
        else:
            lines.append(f"- {tag}{mem.filename} ({ts})")
    return "\n".join(lines)
