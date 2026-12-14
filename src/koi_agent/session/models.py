"""Versioned session records and parent-linked conversation history."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from koi_agent.context import ContextState
from koi_agent.llm.models import Message


class SessionHeader(BaseModel):
    """Session identity and active leaf; model credentials are never stored here."""

    type: Literal["session"] = "session"
    version: Literal[1] = 1
    session_id: str = Field(default_factory=lambda: uuid4().hex, pattern=r"^[0-9a-f]{32}$")
    workspace: str = Field(min_length=1)
    current_id: str | None = None
    created_at: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))

    model_config = ConfigDict(extra="forbid")


class MessageEntry(BaseModel):
    """A conversation message with a stable entry ID and parent pointer."""

    type: Literal["message"] = "message"
    id: str = Field(default_factory=lambda: uuid4().hex, min_length=1)
    parent_id: str | None = None
    message: Message

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def reject_system_message(self) -> MessageEntry:
        if self.message.role == "system":
            raise ValueError("System prompts are rebuilt from the active workspace, not stored.")
        return self


class CompactionEntry(BaseModel):
    """Latest summary snapshot, bound to the active conversation leaf."""

    type: Literal["compaction"] = "compaction"
    current_id: str | None = None
    state: ContextState = Field(default_factory=ContextState)

    model_config = ConfigDict(extra="forbid")


class Session(BaseModel):
    """Raw history plus a summary view; branching operations are not exposed yet."""

    header: SessionHeader
    entries: list[MessageEntry] = Field(default_factory=list)
    compaction: CompactionEntry = Field(default_factory=CompactionEntry)

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_history(self) -> Session:
        known: set[str] = set()
        roots = 0
        for entry in self.entries:
            if entry.id in known:
                raise ValueError(f"Duplicate session entry ID: {entry.id}")
            if entry.parent_id is None:
                roots += 1
            elif entry.parent_id not in known:
                raise ValueError(f"Missing or out-of-order parent: {entry.parent_id}")
            known.add(entry.id)
        if roots > 1:
            raise ValueError("A session must have a single conversation root.")
        if self.entries and self.header.current_id not in known:
            raise ValueError("The active session leaf does not exist.")
        if not self.entries and self.header.current_id is not None:
            raise ValueError("An empty session cannot have an active leaf.")
        if self.compaction.current_id != self.header.current_id:
            raise ValueError("Compaction state belongs to a different conversation leaf.")
        messages = self.messages()
        count = self.compaction.state.compacted_message_count
        if count > len(messages):
            raise ValueError("Compaction coverage exceeds the active branch.")
        if count and count < len(messages) and messages[count].role != "user":
            raise ValueError("Compaction must retain a complete user turn.")
        return self

    #从当前 Session 的活动叶子节点开始，沿着 parent_id 一直向前追溯，最后返回从最早消息到当前消息的完整对话列表。
    def messages(self) -> list[Message]:
        """Follow the active leaf's parents, then return root-to-leaf messages."""
        by_id = {entry.id: entry for entry in self.entries}
        current = self.header.current_id
        result: list[Message] = []
        seen: set[str] = set()
        while current is not None:
            if current in seen or current not in by_id:
                raise ValueError("Invalid session parent chain.")
            seen.add(current)
            entry = by_id[current]
            result.append(entry.message)
            current = entry.parent_id
        return list(reversed(result))
    # 根据最新消息和压缩状态，生成一个更新后的 Session 快照，供后续保存到文件。
    def snapshot(self, messages: list[Message], context: ContextState) -> Session:
        """Extend history while preserving entry IDs; return a new validated snapshot."""
        previous = self.messages()
        if messages[: len(previous)] != previous:
            raise ValueError("Saving cannot rewrite existing session messages.")
        #复制当前的 header，只把 updated_at 更新为当前 UTC 时间
        header = self.header.model_copy(update={"updated_at": datetime.now(UTC)})
        entries = list(self.entries)
        for message in messages[len(previous) :]:
            entry = MessageEntry(parent_id=header.current_id, message=message.model_copy(deep=True))
            entries.append(entry)
            header.current_id = entry.id
        return Session(
            header=header,
            entries=entries,
            compaction=CompactionEntry(current_id=header.current_id, state=context),
        )
