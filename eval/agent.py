"""Harbor BaseAgent adapter driving KoiAgent inside Terminal-Bench 2.0 containers."""

from __future__ import annotations

import contextlib
import json
import os
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from koi_agent.agent.core import Agent, StreamingModel
from koi_agent.agent.prompt import format_rules_section, format_tools_section
from koi_agent.context import ContextManager, load_context_config
from koi_agent.llm import LLMClient, LLMConfig, Message, StreamEvent, load_llm_config
from koi_agent.tools.registry import ToolRegistry

from .tools import build_container_tools


class _UsageTrackingLLM:
    """Thin proxy that sums token usage across every ReAct iteration for Harbor metrics."""

    def __init__(self, inner: StreamingModel) -> None:
        self._inner = inner
        self.input_tokens = 0
        self.output_tokens = 0
        self.cache_tokens = 0

    async def astream(
        self,
        messages: list[Message],
        *,
        tools: list[dict[str, object]] | None = None,
    ) -> AsyncIterator[StreamEvent]:
        stream = self._inner.astream(messages, tools=tools) if tools else self._inner.astream(messages)
        async for event in stream:
            if event.response is not None and isinstance(event.response.usage, dict):
                usage = event.response.usage
                self.input_tokens += int(usage.get("input_tokens") or 0)
                self.output_tokens += int(usage.get("output_tokens") or 0)
                self.cache_tokens += int(
                    usage.get("cache_read_tokens")
                    or usage.get("cache_read_input_tokens")
                    or usage.get("cached_tokens")
                    or 0
                )
            yield event

_REPO_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_CONFIG_PATH = _REPO_ROOT / "config" / "agent.toml"

_EVAL_PREAMBLE = (
    "You are KoiAgent, an autonomous coding agent solving a benchmark task inside a Linux container. "
    "This session is completely non-interactive: NEVER ask the user questions or wait for confirmation. "
    "Explore the workspace, execute commands, make precise file edits, and thoroughly verify that all "
    "task requirements pass before concluding."
)


class KoiHarborAgent(BaseAgent):
    """Harbor adapter that runs KoiAgent's core ReAct loop inside a Docker environment."""

    def __init__(
        self,
        logs_dir: Path,
        model_name: str | None = None,
        *,
        config_path: str | Path | None = None,
        max_iterations: int = 200,
        llm: StreamingModel | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(logs_dir=logs_dir, model_name=model_name, **kwargs)
        self._config_path = Path(config_path) if config_path else _DEFAULT_CONFIG_PATH
        self._max_iterations = max_iterations
        self._injected_llm = llm

    @staticmethod
    def name() -> str:
        return "koi-agent"

    def version(self) -> str | None:
        return "0.1.0"

    async def setup(self, environment: BaseEnvironment) -> None:
        # Configure curl retries inside the container so transient proxy/TLS glitches
        # during Harbor's verifier uv download do not cause false-negative 0 scores.
        with contextlib.suppress(Exception):
            await environment.exec(
                'if [ -f /.dockerenv ] || [ -f /run/.containerenv ]; then '
                'target="${HOME:-/root}/.curlrc"; '
                'if [ -w "${HOME:-/root}" ] && ! grep -q "retry = 5" "$target" 2>/dev/null; then '
                "printf 'retry = 5\\nretry-delay = 2\\nretry-all-errors\\n' >> \"$target\"; "
                "fi; fi",
                timeout_sec=10,
            )

    def _resolve_llm_config(self) -> LLMConfig:
        base_values: dict[str, Any] = {}
        if self._config_path.is_file():
            loaded = load_llm_config(self._config_path)
            base_values = loaded.model_dump()
            base_values["api_key"] = loaded.api_key.get_secret_value()
        else:
            loaded = LLMConfig.from_environment()
            base_values = loaded.model_dump()
            base_values["api_key"] = loaded.api_key.get_secret_value()

        if self.model_name:
            if "/" in self.model_name:
                provider_prefix, model_id = self.model_name.split("/", 1)
                if provider_prefix in ("openai", "deepseek", "anthropic"):
                    base_values["provider"] = provider_prefix
                base_values["model"] = model_id
            else:
                base_values["model"] = self.model_name

        if getattr(self, "_base_url", None):
            base_values["base_url"] = self._base_url
        if getattr(self, "_model_api_key_name", None):
            env_key = os.environ.get(str(self._model_api_key_name))
            if env_key:
                base_values["api_key"] = env_key

        thinking_flag = os.environ.get("KOI_EVAL_THINKING", "").strip().lower()
        if thinking_flag in ("on", "true", "1", "enabled", "yes"):
            extra_body = dict(base_values.get("extra_body") or {})
            extra_body["thinking"] = {"type": "enabled"}
            base_values["extra_body"] = extra_body
        elif thinking_flag in ("off", "false", "0", "disabled", "no"):
            extra_body = dict(base_values.get("extra_body") or {})
            extra_body["thinking"] = {"type": "disabled"}
            base_values["extra_body"] = extra_body

        return LLMConfig.model_validate(base_values)

    def _build_llm(self) -> StreamingModel:
        if self._injected_llm is not None:
            return self._injected_llm
        return LLMClient(self._resolve_llm_config())

    def _build_system_prompt(self, container_cwd: str, tools: list[Any]) -> str:
        sections = [
            _EVAL_PREAMBLE,
            format_tools_section(tools),
            format_rules_section(
                tools,
                prompt_guidelines=(
                    "Do not stop after making edits — run tests or commands to verify the task is fully solved.",
                    "Avoid interactive commands (vim, less, python REPL) that block waiting for stdin.",
                ),
            ),
            f"<cwd>\n{container_cwd}\n</cwd>",
        ]
        return "\n\n".join(sections)

    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        started_at = time.monotonic()
        pwd_res = await environment.exec("pwd", timeout_sec=10)
        container_cwd = (pwd_res.stdout or "/app").strip() or "/app"

        tools = build_container_tools(environment)
        tracked_llm = _UsageTrackingLLM(self._build_llm())
        context_config = (
            load_context_config(self._config_path) if self._config_path.is_file() else None
        )
        agent = Agent(
            llm=tracked_llm,
            system_prompt=self._build_system_prompt(container_cwd, tools),
            tools=ToolRegistry(tools),
            context=ContextManager(tracked_llm, context_config),
            max_tool_iterations=self._max_iterations,
        )

        self.logs_dir.mkdir(parents=True, exist_ok=True)
        trajectory_path = self.logs_dir / "koi_trajectory.jsonl"

        tool_calls_count = 0
        error_count = 0

        try:
            with trajectory_path.open("w", encoding="utf-8") as log_file:
                async for event in agent.answer(instruction):
                    log_file.write(
                        json.dumps(event.model_dump(mode="json"), ensure_ascii=False) + "\n"
                    )
                    log_file.flush()

                    if event.type == "tool_call_started":
                        tool_calls_count += 1
                    elif event.type == "error":
                        error_count += 1
        finally:
            context.n_input_tokens = tracked_llm.input_tokens or None
            context.n_output_tokens = tracked_llm.output_tokens or None
            context.n_cache_tokens = tracked_llm.cache_tokens or None
            context.metadata = {
                **(context.metadata or {}),
                "tool_calls": tool_calls_count,
                "errors": error_count,
                "elapsed_seconds": round(time.monotonic() - started_at, 2),
                "container_cwd": container_cwd,
            }
