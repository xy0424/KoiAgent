"""Container-scoped coding tools forwarding execution to Harbor's BaseEnvironment."""

from __future__ import annotations

import base64
import itertools
import re
import shlex
from typing import Any, Protocol

from pydantic import Field

from koi_agent.tools.core import Tool, ToolArgs, ToolResult

_MAX_OUTPUT_CHARS = 20_000
_HEAD_CHARS = 12_000
_TAIL_CHARS = 6_000
_MAX_READ_BYTES = 128 * 1024
_MAX_EDIT_BYTES = 2 * 1024 * 1024
_WRITE_CHUNK_BYTES = 48 * 1024
_MAX_SEARCH_LINES = 500
_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_CWD_MARKER = "__KOI_CWD__:"


class ExecResultLike(Protocol):
    stdout: str | None
    stderr: str | None
    return_code: int


class ContainerEnvironment(Protocol):
    async def exec(
        self,
        command: str,
        cwd: str | None = None,
        env: dict[str, str] | None = None,
        timeout_sec: int | None = None,
        user: str | int | None = None,
    ) -> ExecResultLike: ...


def _combine_output(result: ExecResultLike) -> str:
    parts = [p for p in (result.stdout or "", result.stderr or "") if p]
    return "\n".join(parts).strip()


def _truncate_output(text: str, limit: int = _MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    omitted = len(text) - (_HEAD_CHARS + _TAIL_CHARS)
    return (
        f"{text[:_HEAD_CHARS]}\n\n"
        f"[... truncated {omitted} chars (total {len(text)} chars) ...]\n\n"
        f"{text[-_TAIL_CHARS:]}"
    )


class ContainerBashArgs(ToolArgs):
    command: str = Field(min_length=1, description="Shell command to run inside the container.")
    timeout_seconds: int = Field(
        default=60,
        ge=1,
        le=300,
        description="Maximum seconds to wait for the command to finish.",
    )


class ContainerReadArgs(ToolArgs):
    path: str = Field(min_length=1, description="File path inside the container.")
    offset: int = Field(default=1, ge=1, description="1-based starting line number.")
    limit: int | None = Field(default=None, ge=1, description="Maximum lines to read.")


class ContainerWriteArgs(ToolArgs):
    path: str = Field(min_length=1, description="File path inside the container.")
    content: str = Field(description="Complete UTF-8 file content to write.")


class ContainerEditBlock(ToolArgs):
    old_text: str = Field(min_length=1, description="Exact unique text block in the original file.")
    new_text: str = Field(description="Replacement text.")


class ContainerEditArgs(ToolArgs):
    path: str = Field(min_length=1, description="Existing file path inside the container.")
    old_text: str | None = Field(
        default=None,
        min_length=1,
        description="Exact unique text block to replace (for a single edit).",
    )
    new_text: str | None = Field(
        default=None,
        description="Replacement text (for a single edit).",
    )
    edits: list[ContainerEditBlock] | None = Field(
        default=None,
        min_length=1,
        description="Multiple disjoint {old_text, new_text} edits to apply atomically in one call.",
    )


class ContainerLsArgs(ToolArgs):
    path: str = Field(default=".", min_length=1, description="Directory path inside the container.")


class ContainerFindArgs(ToolArgs):
    pattern: str = Field(min_length=1, description="Filename glob pattern (e.g. '*.py').")
    path: str = Field(default=".", min_length=1, description="Starting directory.")


class ContainerGrepArgs(ToolArgs):
    pattern: str = Field(min_length=1, description="Extended regular expression pattern.")
    path: str = Field(default=".", min_length=1, description="File or directory to search.")


class _ContainerTool(Tool):
    def __init__(self, environment: ContainerEnvironment) -> None:
        self._env = environment

    async def _read_raw_text(
        self,
        path: str,
        *,
        max_bytes: int = _MAX_READ_BYTES,
    ) -> tuple[str | None, str | None]:
        quoted = shlex.quote(path)
        check = await self._env.exec(
            f"if [ ! -e {quoted} ]; then echo MISSING; "
            f"elif [ -d {quoted} ]; then echo ISDIR; "
            f"else wc -c < {quoted}; fi",
            timeout_sec=15,
        )
        status = (check.stdout or "").strip()
        if status == "MISSING":
            return None, f"Error: File does not exist: {path}"
        if status == "ISDIR":
            return None, f"Error: Path is a directory, not a file: {path}. Use ls instead."
        try:
            size = int(status.split()[0])
            if size > max_bytes:
                return (
                    None,
                    (
                        f"Error: File '{path}' ({size} bytes) exceeds {max_bytes} bytes. "
                        "Use read with offset and limit, or grep to inspect specific lines."
                    ),
                )
        except (ValueError, IndexError):
            pass

        encoded = await self._env.exec(f"base64 < {quoted}", timeout_sec=30)
        if encoded.return_code != 0:
            return None, f"Error: Failed to read '{path}': {_combine_output(encoded)}"
        raw_bytes = base64.b64decode((encoded.stdout or "").encode("ascii"), validate=False)
        return raw_bytes.decode("utf-8", errors="replace"), None

    async def _write_raw_text(self, path: str, content: str) -> str | None:
        quoted = shlex.quote(path)
        raw_bytes = content.encode("utf-8")
        if len(raw_bytes) <= _WRITE_CHUNK_BYTES:
            b64 = base64.b64encode(raw_bytes).decode("ascii")
            cmd = (
                f'mkdir -p "$(dirname -- {quoted})" && '
                f"printf '%s' {shlex.quote(b64)} | base64 -d > {quoted}"
            )
            res = await self._env.exec(cmd, timeout_sec=30)
            if res.return_code != 0:
                return f"Error: Failed to write '{path}': {_combine_output(res)}"
            return None

        tmp_path = f"{path}.koi_tmp"
        quoted_tmp = shlex.quote(tmp_path)
        prep = await self._env.exec(
            f'mkdir -p "$(dirname -- {quoted})" && : > {quoted_tmp}',
            timeout_sec=15,
        )
        if prep.return_code != 0:
            return f"Error: Failed to prepare write for '{path}': {_combine_output(prep)}"

        for offset in range(0, len(raw_bytes), _WRITE_CHUNK_BYTES):
            chunk = raw_bytes[offset : offset + _WRITE_CHUNK_BYTES]
            b64 = base64.b64encode(chunk).decode("ascii")
            res = await self._env.exec(
                f"printf '%s' {shlex.quote(b64)} | base64 -d >> {quoted_tmp}",
                timeout_sec=30,
            )
            if res.return_code != 0:
                await self._env.exec(f"rm -f {quoted_tmp}", timeout_sec=10)
                return f"Error: Failed to write '{path}': {_combine_output(res)}"

        commit = await self._env.exec(f"mv -f {quoted_tmp} {quoted}", timeout_sec=15)
        if commit.return_code != 0:
            await self._env.exec(f"rm -f {quoted_tmp}", timeout_sec=10)
            return f"Error: Failed to finalize write for '{path}': {_combine_output(commit)}"
        return None


class ContainerBashTool(_ContainerTool):
    name = "bash"
    description = "Run a shell command inside the task container and return combined stdout/stderr."
    args_model = ContainerBashArgs
    is_parallel_safe = False
    prompt_snippet = "Execute shell commands inside the container"
    prompt_guidelines = (
        "Use bash to run builds, tests, compilers, package managers, and verification scripts.",
        "Always verify your final changes by running relevant tests or checks before finishing.",
    )

    def __init__(self, environment: ContainerEnvironment) -> None:
        super().__init__(environment)
        self._cwd: str | None = None

    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        command = str(arguments["command"])
        timeout = int(arguments.get("timeout_seconds", 60))
        cd_prefix = f"cd {shlex.quote(self._cwd)} 2>/dev/null || true; " if self._cwd else ""
        wrapped = (
            f"{cd_prefix}"
            "export DEBIAN_FRONTEND=noninteractive PAGER=cat GIT_PAGER=cat CI=true;\n"
            f"{command}\n"
            "__koi_rc=$?\n"
            f'printf "\\n{_CWD_MARKER}%s\\n" "$(pwd)"\n'
            "exit $__koi_rc"
        )
        try:
            res = await self._env.exec(wrapped, timeout_sec=timeout)
        except TimeoutError:
            return ToolResult(content=f"Error: Command timed out after {timeout}s.", is_error=True)
        except Exception as exc:  # noqa: BLE001
            return ToolResult(content=f"Error: {exc}", is_error=True)

        raw_stdout = (res.stdout or "").replace("\r\n", "\n")
        cleaned_lines: list[str] = []
        for line in raw_stdout.split("\n"):
            if line.startswith(_CWD_MARKER):
                detected = line[len(_CWD_MARKER) :].strip()
                if detected:
                    self._cwd = detected
            else:
                cleaned_lines.append(line.rsplit("\r", 1)[-1])
        stdout = "\n".join(cleaned_lines).strip()
        raw_stderr = (res.stderr or "").replace("\r\n", "\n")
        stderr = "\n".join(line.rsplit("\r", 1)[-1] for line in raw_stderr.split("\n")).strip()
        if stdout and stderr:
            combined = f"{stdout}\n\n[stderr]\n{stderr}"
        else:
            combined = stdout or stderr
        combined = _ANSI_ESCAPE_RE.sub("", combined)

        output = _truncate_output(combined) or "(command produced no output)"
        if res.return_code != 0:
            return ToolResult(
                content=f"Error: Command failed with exit code {res.return_code}:\n{output}",
                is_error=True,
                metadata={"exit_code": res.return_code},
            )
        return ToolResult(content=output, is_error=False, metadata={"exit_code": 0})


class ContainerReadTool(_ContainerTool):
    name = "read"
    description = "Read a UTF-8 text file inside the container, optionally slicing by line offset and limit."
    args_model = ContainerReadArgs
    is_parallel_safe = True
    prompt_snippet = "Read file contents"

    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        path = str(arguments["path"])
        offset = int(arguments.get("offset", 1))
        limit = arguments.get("limit")

        if limit is not None:
            quoted = shlex.quote(path)
            end = offset + int(limit) - 1
            res = await self._env.exec(
                f"if [ ! -e {quoted} ]; then echo '__MISSING__' >&2; exit 2; fi; "
                f"if [ -d {quoted} ]; then echo '__ISDIR__' >&2; exit 3; fi; "
                f"sed -n '{offset},{end}p' {quoted}",
                timeout_sec=20,
            )
            if res.return_code == 2:
                return ToolResult(content=f"Error: File does not exist: {path}", is_error=True)
            if res.return_code == 3:
                return ToolResult(content=f"Error: Path is a directory, not a file: {path}", is_error=True)
            if res.return_code != 0:
                return ToolResult(content=f"Error: {_combine_output(res)}", is_error=True)
            return ToolResult(content=_truncate_output(res.stdout or ""), is_error=False)

        text, err = await self._read_raw_text(path)
        if err is not None:
            return ToolResult(content=err, is_error=True)
        assert text is not None
        lines = text.splitlines()
        if offset > 1:
            if offset > len(lines):
                return ToolResult(
                    content=f"Error: Offset {offset} exceeds file length ({len(lines)} lines) in '{path}'.",
                    is_error=True,
                )
            text = "\n".join(lines[offset - 1 :])
        return ToolResult(content=_truncate_output(text), is_error=False)


class ContainerWriteTool(_ContainerTool):
    name = "write"
    description = "Create or overwrite a UTF-8 text file inside the container."
    args_model = ContainerWriteArgs
    is_parallel_safe = False
    prompt_snippet = "Create or overwrite files"

    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        path = str(arguments["path"])
        content = str(arguments["content"])
        err = await self._write_raw_text(path, content)
        if err is not None:
            return ToolResult(content=err, is_error=True)
        return ToolResult(content=f"Wrote {path}.", is_error=False)


class ContainerEditTool(_ContainerTool):
    name = "edit"
    description = (
        "Replace one or more exact unique text blocks in an existing UTF-8 file inside the container. "
        "Pass either (old_text, new_text) or a list of disjoint edits[]."
    )
    args_model = ContainerEditArgs
    is_parallel_safe = False
    prompt_snippet = "Make precise file edits with exact text replacement, including multiple disjoint edits in one call"
    prompt_guidelines = (
        "When changing multiple separate locations in one file, pass them together in edits[] instead of calling edit repeatedly.",
        "Each edits[].old_text is matched against the original file and must not overlap with other edits.",
    )

    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        path = str(arguments["path"])
        raw_edits = arguments.get("edits")
        blocks: list[tuple[str, str]] = []
        if raw_edits:
            for item in raw_edits:
                blocks.append((str(item["old_text"]), str(item["new_text"])))
        elif arguments.get("old_text") is not None and arguments.get("new_text") is not None:
            blocks.append((str(arguments["old_text"]), str(arguments["new_text"])))
        else:
            return ToolResult(
                content="Error: Provide either (old_text, new_text) or a non-empty edits list.",
                is_error=True,
            )

        for idx, (old_text, new_text) in enumerate(blocks, 1):
            if old_text == new_text:
                return ToolResult(
                    content=f"Error: Edit #{idx} has identical old_text and new_text; no changes to apply.",
                    is_error=True,
                )

        text, err = await self._read_raw_text(path, max_bytes=_MAX_EDIT_BYTES)
        if err is not None:
            return ToolResult(content=err, is_error=True)
        assert text is not None

        spans: list[tuple[int, int, str]] = []
        for idx, (old_text, new_text) in enumerate(blocks, 1):
            matches = text.count(old_text)
            if matches == 0:
                return ToolResult(
                    content=f"Error: Edit #{idx} old_text was not found in '{path}'. Read the file to verify exact text.",
                    is_error=True,
                )
            if matches > 1:
                return ToolResult(
                    content=f"Error: Edit #{idx} old_text matched {matches} times in '{path}'; expected exactly 1 match.",
                    is_error=True,
                )
            start = text.index(old_text)
            spans.append((start, start + len(old_text), new_text))

        spans.sort(key=lambda item: item[0])
        for prev, curr in itertools.pairwise(spans):
            if prev[1] > curr[0]:
                return ToolResult(
                    content=f"Error: Overlapping edits detected in '{path}'; merge nearby changes into one edit.",
                    is_error=True,
                )

        updated = text
        for start, end, new_text in reversed(spans):
            updated = updated[:start] + new_text + updated[end:]

        write_err = await self._write_raw_text(path, updated)
        if write_err is not None:
            return ToolResult(content=write_err, is_error=True)
        if len(blocks) == 1:
            return ToolResult(content=f"Edited {path}.", is_error=False)
        return ToolResult(content=f"Applied {len(blocks)} edits to {path}.", is_error=False)


class ContainerLsTool(_ContainerTool):
    name = "ls"
    description = "List files and directories inside a container directory."
    args_model = ContainerLsArgs
    is_parallel_safe = True
    prompt_snippet = "List directory contents"

    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        path = str(arguments.get("path", "."))
        res = await self._env.exec(f"ls -la {shlex.quote(path)}", timeout_sec=15)
        if res.return_code != 0:
            return ToolResult(content=f"Error: {_combine_output(res)}", is_error=True)
        return ToolResult(content=_truncate_output(res.stdout or "(empty directory)"), is_error=False)


class ContainerFindTool(_ContainerTool):
    name = "find"
    description = "Find files by filename glob pattern inside the container."
    args_model = ContainerFindArgs
    is_parallel_safe = True
    prompt_snippet = "Find files by filename glob pattern"

    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        pattern = str(arguments["pattern"])
        path = str(arguments.get("path", "."))
        cmd = (
            f"find {shlex.quote(path)} -name {shlex.quote(pattern)} "
            f"-not -path '*/.git/*' 2>/dev/null | head -n {_MAX_SEARCH_LINES}"
        )
        res = await self._env.exec(cmd, timeout_sec=20)
        output = (res.stdout or "").strip()
        return ToolResult(content=_truncate_output(output or "No matching files found."), is_error=False)


class ContainerGrepTool(_ContainerTool):
    name = "grep"
    description = "Search text files in the container with an extended regular expression."
    args_model = ContainerGrepArgs
    is_parallel_safe = True
    prompt_snippet = "Search file contents for patterns"

    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        pattern = str(arguments["pattern"])
        path = str(arguments.get("path", "."))
        cmd = (
            f"grep -rnE --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=__pycache__ "
            f"-e {shlex.quote(pattern)} {shlex.quote(path)} 2>/dev/null | head -n {_MAX_SEARCH_LINES}"
        )
        res = await self._env.exec(cmd, timeout_sec=20)
        output = (res.stdout or "").strip()
        return ToolResult(content=_truncate_output(output or "No matches found."), is_error=False)


def build_container_tools(environment: ContainerEnvironment) -> list[Tool]:
    """Build the 7 container-bound coding tools for Harbor evaluation."""
    return [
        ContainerReadTool(environment),
        ContainerWriteTool(environment),
        ContainerEditTool(environment),
        ContainerBashTool(environment),
        ContainerGrepTool(environment),
        ContainerFindTool(environment),
        ContainerLsTool(environment),
    ]
