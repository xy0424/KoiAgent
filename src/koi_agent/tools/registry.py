"""Tool registration and safe normalization of tool execution results."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable, Sequence

from pydantic import ValidationError

from koi_agent.llm import ToolCall

from .core import Tool, ToolResult
from .output_store import ToolOutputStore


class ToolRegistry:
    """Own the active tools for one Agent and expose their model schemas."""

    def __init__(
        self,
        tools: Iterable[Tool] = (),
        *,
        output_store: ToolOutputStore | None = None,
    ) -> None:
        self._tools = {tool.name: tool for tool in tools}
        self._output_store = output_store

    @property
    def schemas(self) -> list[dict[str, object]]:
        return [tool.schema() for tool in self._tools.values()]

    def can_run_in_parallel(self, calls: Sequence[ToolCall]) -> bool:
        """仅当批次内有多个调用且全员为并发安全（只读）工具时，允许整批并发执行。"""
        if len(calls) <= 1:
            return False
        for call in calls:
            tool = self._tools.get(call.name)
            if tool is None or not tool.is_parallel_safe:
                return False
        return True

    def partition_tool_calls(self, calls: Sequence[ToolCall]) -> list[tuple[bool, list[ToolCall]]]:
        """参考 CC 连续段切分策略：相邻只读工具合并为并发组，写/命令工具各自独占一组串行。"""
        batches: list[tuple[bool, list[ToolCall]]] = []
        for call in calls:
            tool = self._tools.get(call.name)
            is_safe = tool is not None and tool.is_parallel_safe
            if is_safe and batches and batches[-1][0]:
                batches[-1][1].append(call)
            else:
                batches.append((is_safe, [call]))
        return batches

    async def execute_batch(self, calls: Sequence[ToolCall]) -> list[ToolResult]:
        """按连续段分组执行：只读组内并发，非安全工具独占串行，整体严格按原顺序返回结果。"""
        if not calls:
            return []
        results: list[ToolResult] = []
        for is_parallel, batch in self.partition_tool_calls(calls):
            if is_parallel and len(batch) > 1:
                results.extend(await asyncio.gather(*(self.execute(call) for call in batch)))
            else:
                for call in batch:
                    results.append(await self.execute(call))
        return results

    async def execute(self, call: ToolCall) -> ToolResult:
        tool = self._tools.get(call.name)
        if tool is None:
            available = ", ".join(self._tools) or "(none)"
            return ToolResult(
                content=f"Error: Unknown tool '{call.name}'. Available tools: {available}",
                is_error=True,
            )

        try:
            validated = tool.args_model.model_validate(call.arguments)
        except ValidationError as exc:
            detail = self._format_validation_error(exc)
            return ToolResult(
                content=f"Error: Invalid arguments for tool '{call.name}': {detail}",
                is_error=True,
            )

        try:
            coro = tool.execute(validated.model_dump())
            if tool.timeout_seconds is not None:
                result = await asyncio.wait_for(coro, timeout=tool.timeout_seconds)
            else:
                result = await coro
        except TimeoutError:
            return ToolResult(
                content=f"Error: Tool '{call.name}' timed out after {tool.timeout_seconds:g}s.",
                is_error=True,
            )
        except Exception as exc:  # noqa: BLE001 - tool failures become model observations.
            return ToolResult(content=f"Error: Tool '{call.name}' failed: {exc}", is_error=True)

        result = self._normalize_error(result)
        if self._output_store is not None:
            return self._output_store.persist_if_needed(call, result)
        return result

    @staticmethod
    def _format_validation_error(exc: ValidationError) -> str:
        items = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", ())) or "arguments"
            items.append(f"{loc}: {err['msg']}")
        return "; ".join(items)

    @staticmethod
    def _normalize_error(result: ToolResult) -> ToolResult:
        if result.is_error and not result.content.lstrip().startswith("Error:"):
            return result.model_copy(update={"content": f"Error: {result.content}"})
        return result
