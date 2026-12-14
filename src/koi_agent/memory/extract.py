"""Background implicit memory extraction modeled after Claude Code's extractMemories."""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from koi_agent.llm.models import Message
from koi_agent.memory.memdir import ensure_memory_dir_exists
from koi_agent.memory.scan import ENTRYPOINT_NAME, format_memory_manifest, scan_memory_files

if TYPE_CHECKING:
    from koi_agent.agent.core import StreamingModel

logger = logging.getLogger(__name__)

_EXTRACT_TIMEOUT_SECONDS = 45.0
_MAX_EXTRACT_ITERATIONS = 6
_MAX_TRANSCRIPT_CHARS = 16_000
_RECALLED_BLOCK_RE = re.compile(r"<relevant_memories>.*?</relevant_memories>\s*", re.DOTALL)

_EXTRACTOR_SYSTEM_PROMPT = (
    "You are a silent background memory extractor.\n"
    "Review the recent conversation turns and decide if there are any durable, non-obvious facts "
    "worth remembering across future sessions (user preferences, feedback/corrections, or project decisions).\n\n"
    "Rules:\n"
    "- Your workspace IS the memory directory. Use relative filenames (e.g. `feedback_tests.md`, `MEMORY.md`).\n"
    "- If nothing durable and worth saving happened in these turns, reply with 'NO_UPDATE' and call NO tools.\n"
    "- DO NOT save code architecture, file paths, git history, or one-off debugging steps derivable from the repo.\n"
    "- If updating an existing topic from the manifest, use `read` then `edit` in place instead of creating duplicates.\n"
    "- For a new memory: (1) write a topic `.md` file with YAML frontmatter (`name`, `description`, `type: user | feedback | project`), "
    f"and (2) add a concise one-line bullet to `{ENTRYPOINT_NAME}` (<= 150 chars).\n"
    "- Never write detailed content directly into MEMORY.md."
)


def has_explicit_memory_write(
    messages: Sequence[Message],
    memory_dir: Path,
    workspace: Path,
) -> bool:
    """Return True if the main agent already wrote/edited any file inside `memory_dir`."""
    resolved_mem_dir = memory_dir.resolve()
    resolved_workspace = workspace.resolve()
    for msg in messages:
        if msg.role != "assistant":
            continue
        for call in msg.tool_calls:
            if call.name not in {"write", "edit"}:
                continue
            raw_path = call.arguments.get("path")
            if not isinstance(raw_path, str) or not raw_path.strip():
                continue
            candidate = Path(raw_path)
            target = (candidate if candidate.is_absolute() else resolved_workspace / candidate).resolve()
            try:
                target.relative_to(resolved_mem_dir)
                return True
            except ValueError:
                continue
    return False


def _format_transcript(messages: Sequence[Message]) -> str:
    lines: list[str] = []
    for msg in messages:
        if msg.role == "user":
            clean = _RECALLED_BLOCK_RE.sub("", msg.content).strip()
            if clean:
                lines.append(f"User: {clean}")
        elif msg.role == "assistant" and msg.content.strip():
            lines.append(f"Assistant: {msg.content.strip()}")
    text = "\n\n".join(lines)
    if len(text) > _MAX_TRANSCRIPT_CHARS:
        return text[-_MAX_TRANSCRIPT_CHARS:]
    return text


class MemoryExtractor:
    """Debounced background memory extractor with CC-style trailing stash."""

    def __init__(
        self,
        *,
        memory_dir: Path,
        workspace: Path,
        llm: StreamingModel,
        initial_cursor: int = 0,
        timeout_seconds: float = _EXTRACT_TIMEOUT_SECONDS,
    ) -> None:
        self._memory_dir = memory_dir.resolve()
        self._workspace = workspace.resolve()
        self._llm = llm
        self._cursor = initial_cursor
        self._timeout_seconds = timeout_seconds
        self._in_progress = False
        self._stashed_messages: list[Message] | None = None
        self._task: asyncio.Task[None] | None = None

    def set_cursor(self, cursor: int) -> None:
        """Advance the cursor (e.g. after restoring historical messages on session load)."""
        self._cursor = max(0, cursor)

    def schedule(self, messages: Sequence[Message]) -> None:
        """Schedule background extraction for new turns, stashing if one is already running."""
        non_system = [m for m in messages if m.role != "system"]
        if len(non_system) <= self._cursor:
            return
        if self._in_progress:
            # 上一次提取还在后台跑：暂存最新消息快照，等当前结束后自动补跑一次（trailing extraction）
            self._stashed_messages = list(non_system)
            return

        new_slice = non_system[self._cursor :]
        if has_explicit_memory_write(new_slice, self._memory_dir, self._workspace):
            # 主线程本轮已显式写过记忆，跳过后台重复提取
            self._cursor = len(non_system)
            return

        self._in_progress = True
        self._task = asyncio.create_task(self._run_drain_loop(list(non_system)))

    async def wait_idle(self) -> None:
        """Wait for any active background extraction task to finish."""
        if self._task is not None:
            await self._task

    async def _run_drain_loop(self, initial_snapshot: list[Message]) -> None:
        current = initial_snapshot
        try:
            while True:
                new_slice = current[self._cursor :]
                self._cursor = len(current)
                if new_slice and not has_explicit_memory_write(
                    new_slice, self._memory_dir, self._workspace
                ):
                    await asyncio.wait_for(
                        self._extract_once(new_slice),
                        timeout=self._timeout_seconds,
                    )
                if self._stashed_messages is None:
                    break
                current = self._stashed_messages
                self._stashed_messages = None
        except Exception:
            logger.debug("Background memory extraction failed; ignoring.", exc_info=True)
        finally:
            self._in_progress = False

    async def _extract_once(self, new_messages: Sequence[Message]) -> None:
        transcript = _format_transcript(new_messages)
        if not transcript:
            return
        ensure_memory_dir_exists(self._memory_dir)
        headers = await asyncio.to_thread(scan_memory_files, self._memory_dir)
        manifest = format_memory_manifest(headers) or "(no existing topic memory files)"

        # 延迟导入以打破 agent.core -> tools.filesystem -> memory -> agent.core 循环引用
        from koi_agent.agent.core import Agent
        from koi_agent.tools.filesystem import EditTool, LsTool, ReadTool, WriteTool
        from koi_agent.tools.registry import ToolRegistry

        # 直接复用我们的 Agent 类，工作区死锁在 memory_dir，无 BashTool，天然安全隔离
        tools = ToolRegistry(
            [
                ReadTool(self._memory_dir),
                WriteTool(self._memory_dir),
                EditTool(self._memory_dir),
                LsTool(self._memory_dir),
            ]
        )
        sub_agent = Agent(
            llm=self._llm,
            system_prompt=_EXTRACTOR_SYSTEM_PROMPT,
            tools=tools,
            max_tool_iterations=_MAX_EXTRACT_ITERATIONS,
        )
        prompt = (
            f"Existing memory files in `{self._memory_dir.as_posix()}`:\n"
            f"{manifest}\n\n"
            f"Recent conversation turns to inspect:\n{transcript}"
        )
        async for _ in sub_agent.answer(prompt):
            pass
