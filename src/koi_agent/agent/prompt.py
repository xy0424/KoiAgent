"""Build coding instructions from workspace guidance and active Agent tools."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path

from koi_agent.tools import Tool

logger = logging.getLogger(__name__)

DEFAULT_PREAMBLE = (
    "You are an expert coding assistant operating inside KoiAgent, a coding agent harness. "
    "You help users by reading files, executing commands, editing code, and writing new files."
)


def format_tools_section(tools: Sequence[Tool]) -> str:
    """Build a concise `<tools>` capability list from currently active tools."""
    visible_tools = [tool for tool in tools if tool.prompt_snippet]
    tools_text = (
        "\n".join(f"- {tool.name}: {tool.prompt_snippet}" for tool in visible_tools)
        if visible_tools
        else "(none)"
    )
    return (
        "<tools>\n"
        f"{tools_text}\n\n"
        "In addition to the tools above, you may have access to other custom tools "
        "depending on the project.\n"
        "</tools>"
    )


def format_rules_section(
    tools: Sequence[Tool], *, prompt_guidelines: Sequence[str] | None = None
) -> str:
    """Build deduplicated tool and coding rules for the active tool set."""
    rules: list[str] = []
    seen: set[str] = set()

    def add_rule(rule: str) -> None:
        normalized = rule.strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            rules.append(f"- {normalized}")

    tool_names = {tool.name for tool in tools}
    if "bash" in tool_names and not {"grep", "find", "ls"} & tool_names:
        add_rule("Use bash for file operations like ls, rg, find")

    for tool in tools:
        for guideline in tool.prompt_guidelines:
            add_rule(guideline)
    for guideline in prompt_guidelines or ():
        add_rule(guideline)

    add_rule("Be concise in your responses")
    add_rule("Show file paths clearly when working with files")
    add_rule("Do not claim that a command, test, or file change succeeded unless its tool result confirms it.")
    add_rule("For risky or destructive actions, explain the intended action and ask the user for confirmation first.")
    return "<rules>\n" + "\n".join(rules) + "\n</rules>"


def format_cwd_section(workspace: Path | str) -> str:
    """Build a normalized `<cwd>` section for the active workspace."""
    normalized_path = str(Path(workspace).resolve()).replace("\\", "/")
    return f"<cwd>\n{normalized_path}\n</cwd>"


def _read_instruction_file(path: Path) -> str | None:
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        logger.debug("Failed to read project instruction file: %s", path, exc_info=True)
        return None
    return f'<project_instructions path="{path}">\n{content}\n</project_instructions>'


def load_project_context(
    workspace: Path | str, *, global_instructions_path: Path | str | None = None
) -> str | None:
    """Load global and workspace-local guidance files in predictable priority order."""
    workspace_path = Path(workspace).resolve()
    contexts: list[str] = []
    seen_paths: set[Path] = set()

    candidates = [Path(global_instructions_path).resolve()] if global_instructions_path else []
    candidates.extend(workspace_path / name for name in ("AGENTS.override.md", "AGENTS.md", "README.md"))

    for path in candidates:
        if not path.is_file() or path in seen_paths:
            continue
        if content := _read_instruction_file(path):
            contexts.append(content)
            seen_paths.add(path)

    if not contexts:
        return None
    return (
        "<project_context>\n"
        "Project-specific instructions and guidelines:\n\n"
        + "\n\n".join(contexts)
        + "\n</project_context>"
    )


def build_default_coding_prompt(
    workspace: Path | str,
    tools: Sequence[Tool],
    *,
    global_instructions_path: Path | str | None = None,
    custom_preamble: str | None = None,
    memory_context: str | None = None,
) -> str:
    """Build identity, tools, rules, CWD, project context, and memory into one system prompt."""
    sections = [
        custom_preamble or DEFAULT_PREAMBLE,
        format_tools_section(tools),
        format_rules_section(tools),
        format_cwd_section(workspace),
        load_project_context(workspace, global_instructions_path=global_instructions_path),
        memory_context,
    ]
    return "\n\n".join(section for section in sections if section)
