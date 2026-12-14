"""Per-turn relevant memory selection (Top 5) and session-scoped deduplication."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from koi_agent.llm.models import Message
from koi_agent.memory.age import memory_age_label, memory_freshness_notice
from koi_agent.memory.scan import MemoryHeader, format_memory_manifest, scan_memory_files

logger = logging.getLogger(__name__)

MAX_RECALL_MEMORIES = 5
_MAX_RECALLED_FILE_BYTES = 16_000
_RECALL_TIMEOUT_SECONDS = 15.0
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)

_SELECTOR_SYSTEM_PROMPT = (
    "You select relevant long-term memory files for a user's current request.\n"
    "Given the user's message and a manifest of available memory files, return ONLY valid JSON:\n"
    '{"selected_memories": ["filename1.md", ...]}\n'
    "Rules:\n"
    f"- Select at most {MAX_RECALL_MEMORIES} filenames that are genuinely useful for this turn.\n"
    "- Only choose filenames that appear verbatim in the manifest.\n"
    '- If none are relevant, return {"selected_memories": []}.\n'
    "- Do not output any explanation outside the JSON object."
)


@dataclass(frozen=True)
class RecalledMemory:
    header: MemoryHeader
    content: str
    age_label: str
    freshness_notice: str


class MemoryRecallState:
    """In-memory session ledger tracking memory files already surfaced in this session."""

    def __init__(self) -> None:
        self._surfaced_paths: set[Path] = set()

    def has(self, path: Path) -> bool:
        return path.resolve() in self._surfaced_paths

    def mark_read(self, path: Path) -> None:
        """Record a memory file read directly by the main agent via ReadTool."""
        self._surfaced_paths.add(path.resolve())

    def filter_and_mark(self, candidates: Sequence[RecalledMemory]) -> list[RecalledMemory]:
        """Strictly filter first, then mark (prevents CC's self-referential filter bug)."""
        fresh = [
            item
            for item in candidates
            if item.header.file_path.resolve() not in self._surfaced_paths
        ]
        for item in fresh:
            self._surfaced_paths.add(item.header.file_path.resolve())
        return fresh


async def _collect_model_text(llm: object, messages: list[Message]) -> str:
    chunks: list[str] = []
    final_text: str | None = None
    stream = llm.astream(messages)  # type: ignore[attr-defined]
    async for event in stream:
        if event.text_delta:
            chunks.append(event.text_delta)
        if event.response is not None and event.response.text:
            final_text = event.response.text
    return final_text if final_text is not None else "".join(chunks)


def _parse_selected_filenames(raw_text: str, valid_names: set[str]) -> list[str]:
    text = raw_text.strip()
    if not text:
        return []
    fenced = _JSON_FENCE_RE.search(text)
    if fenced:
        text = fenced.group(1)
    else:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return []
    if not isinstance(payload, dict):
        return []
    raw_list = payload.get("selected_memories")
    if not isinstance(raw_list, list):
        return []

    selected: list[str] = []
    seen: set[str] = set()
    for item in raw_list:
        if isinstance(item, str) and item in valid_names and item not in seen:
            seen.add(item)
            selected.append(item)
            if len(selected) >= MAX_RECALL_MEMORIES:
                break
    return selected


async def select_relevant_memory_filenames(
    query: str,
    headers: Sequence[MemoryHeader],
    llm: object,
    *,
    timeout_seconds: float = _RECALL_TIMEOUT_SECONDS,
) -> list[str]:
    """Ask `llm` to pick up to 5 relevant memory filenames from the scanned manifest."""
    if not query.strip() or not headers:
        return []
    manifest = format_memory_manifest(list(headers))
    messages = [
        Message.system(_SELECTOR_SYSTEM_PROMPT),
        Message.user(f"User request:\n{query}\n\nAvailable memory files:\n{manifest}"),
    ]
    try:
        raw_text = await asyncio.wait_for(
            _collect_model_text(llm, messages),
            timeout=timeout_seconds,
        )
    except Exception:
        logger.debug("Memory recall selector failed; skipping recall for this turn.", exc_info=True)
        return []
    return _parse_selected_filenames(raw_text, {item.filename for item in headers})


def _load_memory_body(header: MemoryHeader) -> RecalledMemory | None:
    try:
        if header.file_path.stat().st_size > _MAX_RECALLED_FILE_BYTES:
            return None
        content = header.file_path.read_text(encoding="utf-8-sig", errors="replace").strip()
    except OSError:
        return None
    if not content:
        return None
    return RecalledMemory(
        header=header,
        content=content,
        age_label=memory_age_label(header.mtime_seconds),
        freshness_notice=memory_freshness_notice(header.mtime_seconds),
    )


async def recall_relevant_memories(
    query: str,
    memory_dir: Path,
    llm: object,
    state: MemoryRecallState,
) -> list[RecalledMemory]:
    """Scan unseen topic memories, select up to Top 5 via `llm`, load, and deduplicate."""
    headers = await asyncio.to_thread(scan_memory_files, memory_dir)
    unseen_headers = [item for item in headers if not state.has(item.file_path)]
    if not unseen_headers:
        return []

    chosen_names = await select_relevant_memory_filenames(query, unseen_headers, llm)
    if not chosen_names:
        return []

    by_name = {item.filename: item for item in unseen_headers}
    loaded: list[RecalledMemory] = []
    for name in chosen_names:
        memory = await asyncio.to_thread(_load_memory_body, by_name[name])
        if memory is not None:
            loaded.append(memory)

    # 严格遵守 CC 的“先过滤，后标记”顺序，避免自我过滤 bug
    return state.filter_and_mark(loaded)


def format_recalled_memories(memories: Sequence[RecalledMemory]) -> str:
    """Format recalled memories into a `<relevant_memories>` block for the current turn."""
    if not memories:
        return ""
    blocks: list[str] = []
    for item in memories:
        header_line = f"### {item.header.filename} ({item.age_label})"
        if item.freshness_notice:
            blocks.append(f"{header_line}\n> {item.freshness_notice}\n\n{item.content}")
        else:
            blocks.append(f"{header_line}\n\n{item.content}")
    joined = "\n\n---\n\n".join(blocks)
    return (
        "<relevant_memories>\n"
        "The following saved memories may be relevant to the current request:\n\n"
        f"{joined}\n"
        "</relevant_memories>"
    )
