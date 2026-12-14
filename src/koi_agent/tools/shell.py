"""Workspace-scoped terminal tool."""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import Field

from .core import Tool, ToolArgs, ToolResult

_MAX_CAPTURE_CHARS = 2_000_000


class BashArgs(ToolArgs):
    command: str = Field(min_length=1, description="Command to run in the workspace.")
    timeout_seconds: int = Field(
        default=30,
        ge=1,
        le=120,
        description="Maximum seconds to wait for the command to finish.",
    )


@dataclass(frozen=True, slots=True)
class _CommandRunResult:
    returncode: int | None
    output: str
    timed_out: bool = False


class BashTool(Tool):
    """Execute a command from the workspace and return combined terminal output."""

    name = "bash"
    description = "Run a shell command in the workspace and return its output."
    args_model = BashArgs
    prompt_snippet = "Execute shell commands in the workspace"
    prompt_guidelines = (
        "Use bash for commands that require a shell, such as running tests or package scripts.",
        "Prefer dedicated file tools over bash for reading, searching, and editing files.",
    )

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()

    async def execute(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            command = str(arguments["command"])
            timeout = int(arguments.get("timeout_seconds", 30))
            if not command.strip():
                return ToolResult(content="Error: command must not be empty.", is_error=True)

            run = await asyncio.to_thread(self._run, command, timeout)
            output = self._truncate_capture(run.output.strip())

            if run.timed_out:
                message = f"Error: Command timed out after {timeout}s."
                if output:
                    message = f"{message}\n{output}"
                return ToolResult(
                    content=message,
                    is_error=True,
                    metadata={"command": command, "exit_code": None, "timed_out": True},
                )

            rendered = output or "(command produced no output)"
            if run.returncode != 0:
                return ToolResult(
                    content=f"Error: Command failed with exit code {run.returncode}:\n{rendered}",
                    is_error=True,
                    metadata={"command": command, "exit_code": run.returncode},
                )

            return ToolResult(
                content=rendered,
                is_error=False,
                metadata={"command": command, "exit_code": run.returncode},
            )
        except OSError as exc:
            return ToolResult(content=f"Error: {exc}", is_error=True)

    @staticmethod
    def _truncate_capture(output: str) -> str:
        if len(output) > _MAX_CAPTURE_CHARS:
            return f"{output[:_MAX_CAPTURE_CHARS]}\n\n[Output truncated at {_MAX_CAPTURE_CHARS} chars]"
        return output

    @staticmethod
    def _decode_chunk(chunk: str | bytes | None) -> str:
        if chunk is None:
            return ""
        if isinstance(chunk, bytes):
            return chunk.decode("utf-8", errors="replace")
        return chunk

    @staticmethod
    def _kill_process_tree(proc: subprocess.Popen[str]) -> None:
        if proc.poll() is not None:
            return
        if os.name == "nt":
            # Windows: proc.kill() 仅杀外层 cmd.exe，需用 taskkill /F /T 递归清理整棵子进程树
            try:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=5,
                )
            except OSError:
                pass
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                return
            except OSError:
                pass
        try:
            proc.kill()
        except ProcessLookupError:
            return

    def _run(self, command: str, timeout: int) -> _CommandRunResult:
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
        proc = subprocess.Popen(
            command,
            cwd=self.workspace,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            start_new_session=os.name != "nt",
            creationflags=creationflags,
        )
        try:
            stdout, _ = proc.communicate(timeout=timeout)
            return _CommandRunResult(returncode=proc.returncode, output=stdout or "")
        except subprocess.TimeoutExpired as exc:
            partial = self._decode_chunk(exc.output)
            self._kill_process_tree(proc)
            try:
                remaining, _ = proc.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                remaining = ""
            return _CommandRunResult(
                returncode=None,
                output=f"{partial}{self._decode_chunk(remaining)}",
                timed_out=True,
            )
