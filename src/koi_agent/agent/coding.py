"""Code-specific Agent facade that composes the reusable Agent core."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from koi_agent.context import ContextConfig, ContextManager
from koi_agent.memory import (
    ENTRYPOINT_NAME,
    MemoryExtractor,
    MemoryRecallState,
    build_memory_prompt,
    ensure_memory_dir_exists,
    format_recalled_memories,
    get_project_memory_dir,
    get_project_sessions_dir,
    load_memory_entrypoint,
    memory_age_label,
    memory_freshness_notice,
    recall_relevant_memories,
    scan_memory_files,
)
from koi_agent.session import JsonlSessionStore, Session, SessionHeader, SessionStore
from koi_agent.session.recovery import recover_interrupted_tools
from koi_agent.tools import ToolOutputStore, ToolRegistry, build_coding_tools

from .core import Agent, StreamingModel
from .events import AgentEvent
from .prompt import build_default_coding_prompt


class CodingAgent:
    """Configure a general Agent for a coding workspace without subclassing it."""

    def __init__(
        self,
        *,
        workspace: Path,
        llm: StreamingModel,
        system_prompt: str | None = None,
        context_config: ContextConfig | None = None,
        session_store: SessionStore | None = None,
        enable_memory: bool = True,
        enable_memory_recall: bool = True,
        enable_memory_extract: bool = True,
        memory_dir: Path | None = None,
        memory_llm: StreamingModel | None = None,
    ) -> None:
        self.workspace = workspace.resolve()
        self._llm = llm
        self._system_prompt = system_prompt
        self._context_config = context_config
        self._session_store = (
            session_store
            if session_store is not None
            else JsonlSessionStore(get_project_sessions_dir(self.workspace))
        )
        self._has_custom_session_store = session_store is not None
        self._enable_memory = enable_memory
        self._enable_memory_recall = enable_memory_recall
        self._enable_memory_extract = enable_memory_extract
        self._memory_dir = memory_dir.resolve() if memory_dir is not None else None
        self._memory_llm = memory_llm if memory_llm is not None else llm
        self._session = Session(header=SessionHeader(workspace=str(self.workspace)))
        (
            self.agent,
            self._active_memory_dir,
            self._recall_state,
            self._extractor,
        ) = self._build_agent(self.workspace, self._session.header.session_id)

    def _tool_results_dir(self, session_id: str) -> Path | None:
        resolver = getattr(self._session_store, "tool_results_dir_for", None)
        return resolver(session_id) if callable(resolver) else None

    def _resolve_memory_dir(self, workspace: Path) -> Path | None:
        if not self._enable_memory:
            return None
        return self._memory_dir if self._memory_dir is not None else get_project_memory_dir(workspace)

    def _build_agent(
        self, workspace: Path, session_id: str
    ) -> tuple[Agent, Path | None, MemoryRecallState, MemoryExtractor | None]:
        results_dir = self._tool_results_dir(session_id)
        extra_read_roots = (results_dir,) if results_dir is not None else ()

        active_memory_dir = self._resolve_memory_dir(workspace)
        recall_state = MemoryRecallState()
        extractor: MemoryExtractor | None = None
        memory_context: str | None = None
        if active_memory_dir is not None:
            ensure_memory_dir_exists(active_memory_dir)
            memory_context = build_memory_prompt(active_memory_dir)
            if self._enable_memory_extract:
                extractor = MemoryExtractor(
                    memory_dir=active_memory_dir,
                    workspace=workspace,
                    llm=self._memory_llm,
                )

        extra_rw_roots = (active_memory_dir,) if active_memory_dir is not None else ()
        coding_tools = build_coding_tools(
            workspace,
            extra_read_roots=extra_read_roots,
            extra_rw_roots=extra_rw_roots,
            memory_dir=active_memory_dir,
            on_memory_read=recall_state.mark_read if active_memory_dir is not None else None,
        )
        output_store = ToolOutputStore(results_dir) if results_dir is not None else None
        agent = Agent(
            llm=self._llm,
            system_prompt=self._system_prompt
            or build_default_coding_prompt(
                workspace=workspace,
                tools=coding_tools,
                memory_context=memory_context,
            ),
            tools=ToolRegistry(coding_tools, output_store=output_store),
            context=ContextManager(self._llm, self._context_config),
            on_checkpoint=self._save_checkpoint,
        )
        return agent, active_memory_dir, recall_state, extractor

    def _save_checkpoint(self) -> None:
        self.save_session()

    def session_info(self) -> dict[str, Any]:
        """Public metadata only; no credentials, system prompt, or conversation body."""
        return {
            **self._session.header.model_dump(mode="json", exclude={"type", "version"}),
            "message_count": len(self._session.messages()),
            "has_summary": bool(self._session.compaction.state.summary),
        }

    def save_session(self) -> dict[str, Any]:
        """Save raw messages and the summary atomically, retaining stable entry IDs."""
        assert self.agent.context is not None
        messages = [message for message in self.agent.messages if message.role != "system"]
        snapshot = self._session.snapshot(messages, self.agent.context.export_state())
        self._session_store.save(snapshot)
        self._session = snapshot
        return self.session_info()
    #返回保存的会议的json的相关信息
    def list_sessions(self) -> list[dict[str, Any]]:
        return [
            #
            header.model_dump(mode="json", exclude={"type", "version"})
            for header in self._session_store.list_sessions()
        ]

    def load_session(self, session_id: str) -> dict[str, Any]:
        """Prepare a restored agent before switching; failures leave the current one active."""
        loaded = self._session_store.load(session_id)
        workspace = Path(loaded.header.workspace)
        if not workspace.is_absolute() or not workspace.is_dir():
            raise ValueError(
                "The saved session workspace is no longer an existing absolute directory."
            )
        (
            restored,
            restored_memory_dir,
            restored_recall_state,
            restored_extractor,
        ) = self._build_agent(workspace, loaded.header.session_id)
        messages = loaded.messages()
        recovered = recover_interrupted_tools(messages)
        # 这个内容感觉没有什么必要？这里就先注释掉了
        # assert restored.context is not None
        # 把压缩的摘要的一些数据加载进来，由于云端缓存被清除的原因一些设置都是初始化的样子
        restored.context.restore_state(loaded.compaction.state, recovered)
        # 加在系统提示词后面
        restored.messages.extend(recovered)
        # 恢复摘要和压缩覆盖数量。上次 API 返回的实际 token 用量及其对应的消息、工具配置
        # 未随会话持久化，恢复后无法可靠沿用，因此清空估算基准，等待后续请求重新建立。
        if len(recovered) != len(messages):
            loaded = loaded.snapshot(recovered, loaded.compaction.state)
            self._session_store.save(loaded)
        self._session = loaded
        self.workspace = workspace
        self.agent = restored
        self._active_memory_dir = restored_memory_dir
        self._recall_state = restored_recall_state
        if restored_extractor is not None:
            restored_extractor.set_cursor(len(recovered))
        self._extractor = restored_extractor
        return self.session_info()

    def new_session(self) -> dict[str, Any]:
        """Start a fresh empty session in the current workspace."""
        fresh_session = Session(header=SessionHeader(workspace=str(self.workspace)))
        (
            fresh_agent,
            fresh_memory_dir,
            fresh_recall_state,
            fresh_extractor,
        ) = self._build_agent(self.workspace, fresh_session.header.session_id)
        self._session = fresh_session
        self.agent = fresh_agent
        self._active_memory_dir = fresh_memory_dir
        self._recall_state = fresh_recall_state
        self._extractor = fresh_extractor
        return self.session_info()

    def switch_workspace(self, workspace: Path | str) -> dict[str, Any]:
        """Switch to another project folder, rebinding project-scoped sessions and memory."""
        target = Path(workspace).expanduser().resolve()
        if not target.is_dir():
            raise ValueError(f"Workspace directory does not exist: {target}")
        self.workspace = target
        if not self._has_custom_session_store:
            self._session_store = JsonlSessionStore(get_project_sessions_dir(self.workspace))
        session = self.new_session()
        return {
            "workspace": str(self.workspace),
            "session": session,
            "sessions": self.list_sessions(),
        }

    def session_messages(self) -> list[dict[str, Any]]:
        """Return non-system messages for UI rendering, stripping injected recall wrappers."""
        recalled_prefix = re.compile(r"^<relevant_memories>.*?</relevant_memories>\s*", re.DOTALL)
        rendered: list[dict[str, Any]] = []
        for msg in self.agent.messages:
            if msg.role == "system":
                continue
            content = msg.content
            if msg.role == "user":
                content = recalled_prefix.sub("", content)
            rendered.append(
                {
                    "role": msg.role,
                    "content": content,
                    "tool_calls": [call.model_dump(mode="json") for call in msg.tool_calls],
                    "tool_call_id": msg.tool_call_id,
                }
            )
        return rendered

    def list_memories(self) -> dict[str, Any]:
        """Return the project's MEMORY.md index and scanned topic headers for the UI drawer."""
        if not self._enable_memory or self._active_memory_dir is None:
            return {"enabled": False, "memory_dir": None, "entrypoint": "", "items": []}
        entrypoint = load_memory_entrypoint(self._active_memory_dir)
        headers = scan_memory_files(self._active_memory_dir)
        return {
            "enabled": True,
            "memory_dir": str(self._active_memory_dir),
            "entrypoint": entrypoint.content if entrypoint is not None else "",
            "items": [
                {
                    "filename": item.filename,
                    "name": item.name or item.filename,
                    "description": item.description or "",
                    "type": item.type or "note",
                    "age_label": memory_age_label(item.mtime_seconds),
                    "freshness_notice": memory_freshness_notice(item.mtime_seconds),
                }
                for item in headers
            ],
        }

    def set_memory_enabled(self, enabled: bool) -> dict[str, Any]:
        """Toggle all long-term memory features (index, recall, extraction) live without losing chat."""
        self._enable_memory = bool(enabled)
        history = [msg for msg in self.agent.messages if msg.role != "system"]
        compaction_state = (
            self.agent.context.export_state() if self.agent.context is not None else None
        )
        (
            rebuilt_agent,
            rebuilt_memory_dir,
            rebuilt_recall_state,
            rebuilt_extractor,
        ) = self._build_agent(self.workspace, self._session.header.session_id)
        if compaction_state is not None and rebuilt_agent.context is not None:
            rebuilt_agent.context.restore_state(compaction_state, history)
        rebuilt_agent.messages.extend(history)
        if rebuilt_extractor is not None:
            rebuilt_extractor.set_cursor(len(history))
        self.agent = rebuilt_agent
        self._active_memory_dir = rebuilt_memory_dir
        self._recall_state = rebuilt_recall_state
        self._extractor = rebuilt_extractor
        return self.list_memories()

    def read_memory(self, filename: str) -> dict[str, Any]:
        """Safely read one Markdown file inside the active project's memory directory."""
        if self._active_memory_dir is None:
            raise ValueError("Memory is disabled for this session.")
        candidate = (self._active_memory_dir / filename).resolve()
        try:
            candidate.relative_to(self._active_memory_dir)
        except ValueError as exc:
            raise ValueError("Memory path must stay inside the memory directory.") from exc
        if not candidate.is_file():
            raise ValueError(f"Memory file does not exist: {filename}")
        content = candidate.read_text(encoding="utf-8-sig", errors="replace")
        mtime = candidate.stat().st_mtime
        return {
            "filename": candidate.relative_to(self._active_memory_dir).as_posix(),
            "content": content,
            "age_label": memory_age_label(mtime),
            "freshness_notice": "" if candidate.name == ENTRYPOINT_NAME else memory_freshness_notice(mtime),
        }

    async def wait_for_memory_extraction(self) -> None:
        """Wait for any in-flight background memory extraction task to finish."""
        if self._extractor is not None:
            await self._extractor.wait_idle()

    async def answer(self, prompt: str) -> AsyncIterator[AgentEvent]:
        """Delegate turns to the composed general Agent, prefetching and extracting memories."""
        effective_prompt = prompt
        if (
            self._enable_memory
            and self._enable_memory_recall
            and self._active_memory_dir is not None
        ):
            recalled = await recall_relevant_memories(
                prompt,
                self._active_memory_dir,
                self._memory_llm,
                self._recall_state,
            )
            if recalled:
                effective_prompt = f"{format_recalled_memories(recalled)}\n\n{prompt}"

        had_error = False
        async for event in self.agent.answer(effective_prompt):
            if event.type == "error":
                had_error = True
            yield event

        if not had_error and self._extractor is not None:
            self._extractor.schedule(self.agent.messages)
