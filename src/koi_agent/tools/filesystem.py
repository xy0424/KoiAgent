"""Workspace-scoped file inspection and editing tools."""

from __future__ import annotations

import asyncio
import fnmatch
import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from pydantic import Field

from koi_agent.memory import ENTRYPOINT_NAME, memory_freshness_notice

from .core import Tool, ToolArgs, ToolResult

_IGNORED_DIRECTORIES = {".git", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".venv", "__pycache__"}
# 参考cc源码设计
# 单次返回给模型的最大字符数（约 5K tokens，保护上下文窗口）
_MAX_OUTPUT_CHARS = 20_000
# 未传 limit 整篇读取时的最大文件体积（80 KB，读盘前快速拦截大文件）
_MAX_UNBOUNDED_READ_BYTES = 80 * 1024
# 一次性读入内存快路径的最大文件体积（10 MB；超过后改走流式逐行读取，防超大文件占满内存）
_FAST_READ_MAX_BYTES = 10 * 1024 * 1024
_MAX_SEARCH_RESULTS = 500


class ReadArgs(ToolArgs):
    path: str = Field(min_length=1, description="Workspace-relative file path.")
    offset: int = Field(
        default=1,
        ge=1,
        description="1-based line number to start reading from. Omit to start at line 1.",
    )
    limit: int | None = Field(
        default=None,
        ge=1,
        description="Maximum number of lines to read. Provide when reading specific portions of large files.",
    )


class WriteArgs(ToolArgs):
    path: str = Field(min_length=1, description="Workspace-relative file path.")
    content: str = Field(description="Complete file content to write.")


class EditArgs(ToolArgs):
    path: str = Field(min_length=1, description="Workspace-relative file path.")
    old_text: str = Field(min_length=1, description="Exact unique text to replace.")
    new_text: str = Field(description="Replacement text.")


class LsArgs(ToolArgs):
    path: str = Field(default=".", min_length=1, description="Workspace-relative directory path.")


class FindArgs(ToolArgs):
    pattern: str = Field(min_length=1, description="File-name glob pattern.")


class GrepArgs(ToolArgs):
    pattern: str = Field(min_length=1, description="Python regular-expression pattern.")
    path: str = Field(default=".", min_length=1, description="File or directory to search.")


class WorkspaceTool(Tool):
    """Base class that prevents a tool from escaping its assigned workspace."""

    def __init__(
        self,
        workspace: Path,
        *,
        extra_roots: Sequence[Path] = (),
    ) -> None:
        self.workspace = workspace.resolve()
        # 额外的路径，目前是给read 和 grep这两个工具用的，目的是让他们能够查询大文件罗盘之后，保存在我们agent对应文件夹下的内容。
        # 也支持放行当前项目的长期记忆目录（memory/）。
        self._extra_roots = tuple(root.resolve() for root in extra_roots)

    def resolve_path(self, raw_path: str) -> Path:
        candidate = Path(raw_path)
        path = (candidate if candidate.is_absolute() else self.workspace / candidate).resolve()
        for root in (self.workspace, *self._extra_roots):
            try:
                path.relative_to(root)
                return path
            except ValueError:
                continue
        raise ValueError(f"Path must stay inside the workspace: {raw_path}")

    #把绝对路径格式化成“相对于工作区的简短路径字符串”，方便展示
    @staticmethod
    def _display(path: Path, workspace: Path) -> str:
        try:
            return path.relative_to(workspace).as_posix() or "."
        except ValueError:
            return path.as_posix()

    def _is_ignored(self, path: Path) -> bool:
        try:
            parts = path.relative_to(self.workspace).parts
        except ValueError:
            return False
        return any(part in _IGNORED_DIRECTORIES for part in parts)


# 按照cc的思想去做的
# 直接抛出异常让模型自己去处理，还区分了快慢路径
class ReadTool(WorkspaceTool):
    name = "read"
    description = "Read a UTF-8 text file from the workspace, optionally slicing by line offset and limit."
    args_model = ReadArgs
    is_parallel_safe = True
    prompt_snippet = "Read file contents"
    prompt_guidelines = (
        "Use read to examine files instead of cat or sed.",
        "Read relevant files before proposing or making changes.",
        (
            "When a file is too large to read at once, use offset and limit to read specific "
            "lines, or use grep to search for specific content."
        ),
    )

    def __init__(
        self,
        workspace: Path,
        *,
        extra_roots: Sequence[Path] = (),
        memory_dir: Path | None = None,
        on_memory_read: Callable[[Path], None] | None = None,
    ) -> None:
        super().__init__(workspace, extra_roots=extra_roots)
        self._memory_dir = memory_dir.resolve() if memory_dir is not None else None
        self._on_memory_read = on_memory_read

    def _with_memory_freshness(self, path: Path, output: str) -> str:
        if self._memory_dir is None or path.suffix != ".md" or path.name == ENTRYPOINT_NAME:
            return output
        try:
            path.relative_to(self._memory_dir)
        except ValueError:
            return output
        if self._on_memory_read is not None:
            self._on_memory_read(path)
        try:
            notice = memory_freshness_notice(path.stat().st_mtime)
        except OSError:
            return output
        if not notice:
            return output
        return f"<memory_freshness>\n{notice}\n</memory_freshness>\n\n{output}"

    #根据的cc的实现逻辑去重新实现的，cc里面说直接抛出异常给大模型可以减少token的消耗量相较于pi_agent的做法
    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            path = self.resolve_path(str(arguments["path"]))
            # 读取的行数从哪里开始读取（已由 ReadArgs 校验 >= 1，默认 1）
            offset = int(arguments.get("offset", 1))
            # 最多读多少行，可选参数（已由 ReadArgs 校验 >= 1）
            limit = arguments.get("limit")
            if not path.exists():
                return ToolResult(content=f"Error: File does not exist: {path}", is_error=True)
            if path.is_dir():
                return ToolResult(
                    content=f"Error: Path is a directory, not a file: {path}. Use ls to inspect directories.",
                    is_error=True,
                )
            return await asyncio.to_thread(self._read_range, path, offset, limit)
        except (ValueError, OSError) as exc:
            return ToolResult(content=f"Error: {exc}", is_error=True)

    def _read_range(self, path: Path, offset: int, limit: int | None) -> ToolResult:
        display_path = self._display(path, self.workspace)
        # 获取文件的大小
        size_bytes = path.stat().st_size
        # 第一层拦截没有传入限制的行数，并且整个文件大小大于我们的限制直接抛出异常给模型看让他自己处理
        if limit is None and size_bytes > _MAX_UNBOUNDED_READ_BYTES:
            return ToolResult(
                content=(
                    f"Error: File '{display_path}' ({size_bytes} bytes) exceeds the single-read size limit "
                    f"({_MAX_UNBOUNDED_READ_BYTES} bytes). Use offset and limit parameters to read specific "
                    "portions of the file, or search for specific content with grep."
                ),
                is_error=True,
            )
        # 第二层拦截快慢路径分流，当文件大于 10 MB 时，不再一次性读进内存，而是交给 _read_streaming_range 逐行流式读取，只留目标区间、读完即停
        if size_bytes > _FAST_READ_MAX_BYTES:
            assert limit is not None
            return self._read_streaming_range(path, display_path, offset, limit)
        # 一次性读取全部文件然后选取对应的行拿出来
        content = path.read_text(encoding="utf-8", errors="replace")
        # 如果内容为空报错
        if not content:
            if offset > 1:
                return ToolResult(
                    content=f"Error: Offset {offset} exceeds file length (0 lines) in '{display_path}'.",
                    is_error=True,
                )
            return ToolResult(content="", metadata={"path": display_path})

        lines = content.splitlines()
        total_lines = len(lines)
        # 变量要读取的行数小于文件的总行数 直接报错
        if offset > total_lines:
            return ToolResult(
                content=f"Error: Offset {offset} exceeds file length ({total_lines} lines) in '{display_path}'.",
                is_error=True,
            )
        # 正式开始读取
        if offset == 1 and limit is None:
            output = content
        else:
            end = total_lines if limit is None else min(offset - 1 + limit, total_lines)
            output = "\n".join(lines[offset - 1 : end])
        # 最后一层拦截 如果读取的这个字符串长度过大就直接报错，让模型自己去调整
        if len(output) > _MAX_OUTPUT_CHARS:
            return ToolResult(
                content=(
                    f"Error: File content ({len(output)} chars; '{display_path}' has {total_lines} lines total) "
                    f"exceeds the {_MAX_OUTPUT_CHARS}-character read limit. Use offset and limit parameters to "
                    "read specific portions of the file, or search for specific content with grep."
                ),
                is_error=True,
            )

        return ToolResult(
            content=self._with_memory_freshness(path, output),
            metadata={"path": display_path},
        )

    # 按照cc的思路去写，大于某个阈值按照块分快读取，如果超过最大限制直接抛出异常
    @staticmethod
    def _read_streaming_range(path: Path, display_path: str, offset: int, limit: int) -> ToolResult:
        selected: list[str] = []
        selected_chars = 0
        line_number = 0
        max_line_chunk = _MAX_OUTPUT_CHARS + 2

        with path.open("r", encoding="utf-8", errors="replace") as handle:
            while True:
                chunk = handle.readline(max_line_chunk)
                if not chunk:
                    break
                line_number += 1

                if line_number < offset:
                    while chunk and not chunk.endswith("\n"):
                        chunk = handle.readline(65_536)
                    continue

                line = chunk.rstrip("\r\n")
                sep = 1 if selected else 0
                selected_chars += sep + len(line)
                if selected_chars > _MAX_OUTPUT_CHARS:
                    return ToolResult(
                        content=(
                            f"Error: Requested lines ({offset}-{line_number}) in '{display_path}' "
                            f"exceed the {_MAX_OUTPUT_CHARS}-character read limit. Use a smaller limit, "
                            "or search for specific content with grep."
                        ),
                        is_error=True,
                    )
                selected.append(line)
                if len(selected) >= limit:
                    break

        if not selected:
            return ToolResult(
                content=f"Error: Offset {offset} exceeds file length ({line_number} lines) in '{display_path}'.",
                is_error=True,
            )
        return ToolResult(content="\n".join(selected), metadata={"path": display_path})


class WriteTool(WorkspaceTool):
    name = "write"
    description = "Create or replace a UTF-8 text file inside the workspace."
    args_model = WriteArgs
    prompt_snippet = "Create or overwrite files"
    prompt_guidelines = ("Use write only for new files or complete rewrites.",)

    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            path = self.resolve_path(str(arguments["path"]))
            content = str(arguments["content"])
            if path.is_dir():
                return ToolResult(
                    content=f"Error: Cannot write to directory: {self._display(path, self.workspace)}.",
                    is_error=True,
                )
            await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
            await asyncio.to_thread(path.write_text, content, encoding="utf-8")
            return ToolResult(content=f"Wrote {self._display(path, self.workspace)}.")
        except (ValueError, OSError) as exc:
            return ToolResult(content=f"Error: {exc}", is_error=True)


class EditTool(WorkspaceTool):
    name = "edit"
    description = "Replace one exact text block in an existing UTF-8 text file."
    args_model = EditArgs
    prompt_snippet = "Make precise file edits with exact text replacement"
    prompt_guidelines = (
        "Use edit for precise changes (old_text must match exactly once in the file).",
        (
            "Keep old_text as small as possible while still being unique in the file. "
            "Do not pad with large unchanged regions."
        ),
        (
            "Each edit call replaces one text block. Read the updated file before preparing "
            "further edits to the same region."
        ),
    )

    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            path = self.resolve_path(str(arguments["path"]))
            old_text, new_text = str(arguments["old_text"]), str(arguments["new_text"])
            display_path = self._display(path, self.workspace)
            if not path.exists():
                return ToolResult(content=f"Error: File does not exist: {display_path}.", is_error=True)
            if path.is_dir():
                return ToolResult(content=f"Error: Path is a directory, not a file: {display_path}.", is_error=True)
            if old_text == new_text:
                return ToolResult(
                    content="Error: old_text and new_text are identical; no changes to apply.",
                    is_error=True,
                )
            content = await asyncio.to_thread(path.read_text, encoding="utf-8", errors="replace")
            matches = content.count(old_text)
            if matches == 0:
                return ToolResult(
                    content=(
                        f"Error: old_text was not found in {display_path}. "
                        "Read the file to verify the exact text and whitespace."
                    ),
                    is_error=True,
                )
            if matches > 1:
                return ToolResult(
                    content=(
                        f"Error: old_text matched {matches} times in {display_path}; "
                        "expected exactly 1 match. Provide more surrounding context."
                    ),
                    is_error=True,
                )
            await asyncio.to_thread(path.write_text, content.replace(old_text, new_text, 1), encoding="utf-8")
            return ToolResult(content=f"Edited {display_path}.")
        except (ValueError, OSError) as exc:
            return ToolResult(content=f"Error: {exc}", is_error=True)


class LsTool(WorkspaceTool):
    name = "ls"
    description = "List files and directories inside a workspace directory."
    args_model = LsArgs
    is_parallel_safe = True
    prompt_snippet = "List directory contents"

    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            path = self.resolve_path(str(arguments.get("path", ".")))
            if not path.exists():
                return ToolResult(content=f"Error: Directory does not exist: {path}", is_error=True)
            if not path.is_dir():
                return ToolResult(
                    content=f"Error: Path is not a directory: {path}. Use read to inspect files.",
                    is_error=True,
                )
            entries = await asyncio.to_thread(
                lambda: sorted(path.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower()))
            )
            lines = [
                f"{'[dir] ' if entry.is_dir() else ''}{entry.name}"
                for entry in entries
                if entry.name not in _IGNORED_DIRECTORIES
            ]
            return ToolResult(content="\n".join(lines) or "(empty directory)")
        except (ValueError, OSError) as exc:
            return ToolResult(content=f"Error: {exc}", is_error=True)


class FindTool(WorkspaceTool):
    name = "find"
    description = "Find workspace files by a glob pattern, such as '*.py' or 'test_*.py'."
    args_model = FindArgs
    is_parallel_safe = True
    prompt_snippet = "Find files by filename glob pattern"

    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            pattern = str(arguments["pattern"])
            matches, truncated = await asyncio.to_thread(self._find, pattern)
            if not matches:
                return ToolResult(content="No matching files found.")
            content = "\n".join(matches)
            if truncated:
                content = (
                    f"{content}\n\n[Results truncated at {_MAX_SEARCH_RESULTS} matches. "
                    "Use a more specific pattern.]"
                )
            return ToolResult(content=content)
        except OSError as exc:
            return ToolResult(content=f"Error: {exc}", is_error=True)

    def _find(self, pattern: str) -> tuple[list[str], bool]:
        matches = sorted(
            self._display(path, self.workspace)
            for path in self.workspace.rglob("*")
            if path.is_file()
            and not any(part in _IGNORED_DIRECTORIES for part in path.relative_to(self.workspace).parts)
            and fnmatch.fnmatch(path.name, pattern)
        )
        if len(matches) > _MAX_SEARCH_RESULTS:
            return matches[:_MAX_SEARCH_RESULTS], True
        return matches, False


class GrepTool(WorkspaceTool):
    name = "grep"
    description = "Search UTF-8 workspace files with a regular expression and return matching path:line:text entries."
    args_model = GrepArgs
    is_parallel_safe = True
    prompt_snippet = "Search file contents for patterns (Python regular expressions)"

    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        pattern = str(arguments["pattern"])
        try:
            expression = re.compile(pattern)
        except re.error as exc:
            return ToolResult(content=f"Error: Invalid regular expression '{pattern}': {exc}", is_error=True)

        try:
            root = self.resolve_path(str(arguments.get("path", ".")))
            if not root.exists():
                return ToolResult(content=f"Error: Search path does not exist: {root}", is_error=True)
            matches, truncated = await asyncio.to_thread(self._grep, root, expression)
            if not matches:
                return ToolResult(content="No matches found.")
            content = "\n".join(matches)
            if truncated:
                content = (
                    f"{content}\n\n[Results truncated at {_MAX_SEARCH_RESULTS} matches. "
                    "Narrow the path or pattern.]"
                )
            return ToolResult(content=content)
        except (ValueError, OSError) as exc:
            return ToolResult(content=f"Error: {exc}", is_error=True)

    def _grep(self, root: Path, expression: re.Pattern[str]) -> tuple[list[str], bool]:
        paths = [root] if root.is_file() else root.rglob("*")
        matches: list[str] = []
        for path in paths:
            if not path.is_file() or self._is_ignored(path):
                continue
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for line_number, line in enumerate(lines, start=1):
                if expression.search(line):
                    if len(matches) >= _MAX_SEARCH_RESULTS:
                        return matches, True
                    matches.append(f"{self._display(path, self.workspace)}:{line_number}:{line}")
        return matches, False
