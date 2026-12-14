"""Atomic JSONL session snapshots stored beside the Code Agent source project."""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Protocol

from koi_agent.session.models import CompactionEntry, MessageEntry, Session, SessionHeader

# Resolve from this module, never Path.cwd() or the workspace being edited.
DEFAULT_SESSION_ROOT = Path(__file__).resolve().parents[3] / ".koi_agent" / "sessions"


class SessionStore(Protocol):
    """Small storage boundary used by the coding facade."""

    def save(self, session: Session) -> None: ...

    def load(self, session_id: str) -> Session: ...

    def list_sessions(self) -> list[SessionHeader]: ...


class JsonlSessionStore:
    """One versioned file per session; replace only after a complete snapshot is synced."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root if root is not None else DEFAULT_SESSION_ROOT).resolve()

    def session_dir_for(self, session_id: str) -> Path:
        if re.fullmatch(r"[0-9a-f]{32}", session_id) is None:
            raise ValueError("session_id must be 32 lowercase hexadecimal characters.")
        return self.root / session_id

    def path_for(self, session_id: str) -> Path:
        return self.session_dir_for(session_id) / "session.jsonl"

    def tool_results_dir_for(self, session_id: str) -> Path:
        return self.session_dir_for(session_id) / "tool-results"

    def save(self, session: Session) -> None:
        # Revalidate before touching disk, including parent links and summary coverage.
        session = Session.model_validate(session.model_dump())
        target = self.path_for(session.header.session_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=target.parent,
                prefix=f".{session.header.session_id}.",
                suffix=".tmp",
                delete=False,
            ) as stream:
                temp_path = Path(stream.name)
                for record in [session.header, *session.entries, session.compaction]:
                    stream.write(record.model_dump_json() + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_path, target)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
    #
    def load(self, session_id: str) -> Session:
        path = self.path_for(session_id)
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError as exc:
            raise ValueError(f"Session not found: {session_id}") from exc
        try:
            if len(lines) < 2:
                raise ValueError("Missing session header or compaction state.")
            header = SessionHeader.model_validate_json(lines[0])
            if header.session_id != session_id:
                raise ValueError("Session header ID does not match its filename.")
            entries = [MessageEntry.model_validate_json(line) for line in lines[1:-1]]
            compaction = CompactionEntry.model_validate_json(lines[-1])
            return Session(header=header, entries=entries, compaction=compaction)
        except ValueError as exc:
            # Never echo raw message contents or Pydantic input values in RPC errors.
            raise ValueError(f"Invalid session file: {session_id}") from exc

    def list_sessions(self) -> list[SessionHeader]:
        result: list[SessionHeader] = []
        for path in self.root.glob("*/session.jsonl"):
            session_id = path.parent.name
            if re.fullmatch(r"[0-9a-f]{32}", session_id) is None:
                continue
            try:
                with path.open(encoding="utf-8") as stream:
                    header = SessionHeader.model_validate(json.loads(stream.readline()))
                if header.session_id == session_id:
                    result.append(header)
            except (ValueError, OSError):
                continue
        return sorted(result, key=lambda header: header.updated_at, reverse=True)
