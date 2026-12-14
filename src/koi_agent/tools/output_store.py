"""Persist oversized tool outputs to disk and return bounded previews."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from koi_agent.llm import ToolCall

from .core import ToolResult

DEFAULT_PERSIST_THRESHOLD_CHARS = 20_000
DEFAULT_PREVIEW_CHARS = 2_000
DEFAULT_EXEMPT_TOOLS = frozenset({"read"})


class ToolOutputStore:
    """Write large tool outputs once under a session directory and return a preview."""

    def __init__(
        self,
        results_dir: Path,
        *,
        max_chars: int = DEFAULT_PERSIST_THRESHOLD_CHARS,
        preview_chars: int = DEFAULT_PREVIEW_CHARS,
        exempt_tools: frozenset[str] = DEFAULT_EXEMPT_TOOLS,
    ) -> None:
        self.results_dir = results_dir.resolve()
        self.max_chars = max_chars
        self.preview_chars = preview_chars
        self.exempt_tools = exempt_tools

    def persist_if_needed(self, call: ToolCall, result: ToolResult) -> ToolResult:
        if call.name in self.exempt_tools or len(result.content) <= self.max_chars:
            return result

        filepath = self.results_dir / f"{self._safe_filename(call.id)}.txt"
        try:
            self.results_dir.mkdir(parents=True, exist_ok=True)
            with filepath.open("x", encoding="utf-8") as handle:
                handle.write(result.content)
        except FileExistsError:
            pass
        except OSError:
            return result

        preview = self._build_preview(result.content, self.preview_chars)
        body = (
            "<persisted-output>\n"
            f"Output too large ({len(result.content)} chars). Full output saved to: {filepath.as_posix()}\n\n"
            f"Preview (first {self.preview_chars} chars):\n"
            f"{preview}\n...\n\n"
            "Use read (with offset and limit) or grep on the saved file path to inspect the rest of the output.\n"
            "</persisted-output>"
        )
        return ToolResult(
            content=body,
            is_error=result.is_error,
            metadata={
                **result.metadata,
                "persisted_output_path": filepath.as_posix(),
                "original_chars": len(result.content),
            },
        )
    # 命名一个安全的文件名字
    @staticmethod
    def _safe_filename(tool_call_id: str) -> str:
        cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", tool_call_id).strip("._")
        if not cleaned or len(cleaned) > 80:
            return hashlib.sha256(tool_call_id.encode("utf-8")).hexdigest()[:24]
        return cleaned
    #切出尽量不断半行的预览
    @staticmethod
    def _build_preview(content: str, limit: int) -> str:
        if len(content) <= limit:
            return content
        snippet = content[:limit]
        last_nl = snippet.rfind("\n")
        if last_nl > limit // 2:
            return snippet[:last_nl]
        return snippet
