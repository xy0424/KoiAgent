"""Local coding tools available to the Code Agent ReAct loop."""

from collections.abc import Callable, Sequence
from pathlib import Path

from .core import Tool, ToolArgs, ToolResult
from .filesystem import EditTool, FindTool, GrepTool, LsTool, ReadTool, WriteTool
from .output_store import ToolOutputStore
from .registry import ToolRegistry
from .shell import BashTool


def build_coding_tools(
    workspace: Path,
    *,
    extra_read_roots: Sequence[Path] = (),
    extra_rw_roots: Sequence[Path] = (),
    memory_dir: Path | None = None,
    on_memory_read: Callable[[Path], None] | None = None,
) -> list[Tool]:
    """Build the seven workspace-bound tools used by the coding Agent."""
    read_roots = (*extra_read_roots, *extra_rw_roots)
    return [
        ReadTool(
            workspace,
            extra_roots=read_roots,
            memory_dir=memory_dir,
            on_memory_read=on_memory_read,
        ),
        WriteTool(workspace, extra_roots=extra_rw_roots),
        EditTool(workspace, extra_roots=extra_rw_roots),
        BashTool(workspace),
        GrepTool(workspace, extra_roots=read_roots),
        FindTool(workspace),
        LsTool(workspace, extra_roots=extra_rw_roots),
    ]


__all__ = [
    "BashTool",
    "EditTool",
    "FindTool",
    "GrepTool",
    "LsTool",
    "ReadTool",
    "Tool",
    "ToolArgs",
    "ToolOutputStore",
    "ToolRegistry",
    "ToolResult",
    "WriteTool",
    "build_coding_tools",
]
