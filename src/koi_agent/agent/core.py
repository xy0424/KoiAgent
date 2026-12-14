"""Provider-neutral Agent core: LLM, messages, and streamed turn events."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Protocol

from koi_agent.context import ContextManager
from koi_agent.llm import Message, StreamEvent, ToolCall
from koi_agent.llm.models import FinishReason
from koi_agent.tools import ToolRegistry, ToolResult

from .events import AgentEvent
from .recovery import (
    RetryPolicy,
    extract_retry_after,
    is_context_overflow,
    is_retryable_error,
    repair_tool_pairs,
)

_MAX_OUTPUT_RECOVERY_ATTEMPTS = 3
_OUTPUT_RECOVERY_PROMPT = (
    "Output token limit hit. Resume directly — no apology, no recap of what you were doing. "
    "Pick up mid-thought if that is where the cut happened. Break remaining work into smaller pieces."
)


class StreamingModel(Protocol):
    """The narrow LLM capability needed by the conversational agent."""

    def astream(
        self, messages: list[Message], *, tools: list[dict[str, object]] | None = None
    ) -> AsyncIterator[StreamEvent]: ...


class AnsweringAgent(Protocol):
    """The narrow Agent contract consumed by the RPC server."""

    def answer(self, prompt: str) -> AsyncIterator[AgentEvent]: ...


class Agent:
    """General-purpose Agent that owns an LLM, system prompt, and message history."""

    def __init__(
        self,
        *,
        llm: StreamingModel,
        system_prompt: str | None = None,
        tools: ToolRegistry | None = None,
        context: ContextManager | None = None,
        max_tool_iterations: int = 20,
        retry_policy: RetryPolicy | None = None,
        on_checkpoint: Callable[[], None] | None = None,
    ) -> None:
        self.llm = llm
        self.messages = [Message.system(system_prompt)] if system_prompt else []
        self.tools = tools or ToolRegistry()
        self.context = context
        self.max_tool_iterations = max_tool_iterations
        self.retry_policy = retry_policy or RetryPolicy()
        self._on_checkpoint = on_checkpoint

    def _checkpoint(self) -> None:
        """Notify the composing application after durable conversation state changes."""
        if self._on_checkpoint is not None:
            self._on_checkpoint()

    async def answer(self, prompt: str) -> AsyncIterator[AgentEvent]:
        """Run a streamed ReAct turn and retain user, model, and tool messages."""
        user_message = Message.user(prompt)
        self.messages.append(user_message)
        # 这里给的是save_session的的函数
        self._checkpoint()
        request_messages = list(self.messages)
        output_recovery_count = 0

        for iteration in range(self.max_tool_iterations):
            tool_schemas = self.tools.schemas or None
            context_view = (
                await self.context.prepare(request_messages, tools=tool_schemas)
                if self.context
                else None
            )
            model_messages = context_view.messages if context_view else request_messages
            if context_view and context_view.compacted:
                self._checkpoint()
                yield AgentEvent(
                    type="context_compacted",
                    metadata={
                        "tokens_before": context_view.tokens_before,
                        "tokens_after": context_view.tokens_after,
                        "summarized_messages": context_view.summarized_messages,
                    },
                )

            # 发请求前做一次工具配对校验/自愈，确保无悬空 tool_calls 或孤儿 tool 消息
            # 这条是为后续添加新功能做鲁棒的 因为目前我们在压缩的时候已经做了防治孤儿工具的存在，所以目前看这个内容是没有必要的
            model_messages = repair_tool_pairs(model_messages)

            # 模型调用 + 二级被动压缩（ReactiveCompact）+ 429/5xx 有限重试
            # 备注：
            # - 每次新 LLM 请求重试计数都从 0 重新开始（1s -> 2s -> 4s），不跨请求累计。
            # - 暂未引入 CC 的一级 CollapseDrain（后台上下文折叠），超限时直接强压一次再重发。
            # - 529 归入 >=500 统一重试，暂不切备用模型。
            # 流异常提前结束了、没拿到完整响应，后面会直接报 error 退出
            response = None
            # 被动压缩的“每轮最多 1 次”防死循环锁。
            reactive_compacted = False
            # 本轮请求的重试次数计数器
            retry_attempt = 0

            while True:
                # 这一次流式请求中，有没有已经向终端输出过正文文字
                emitted_text = False
                try:
                    stream = (
                        self.llm.astream(model_messages, tools=tool_schemas)
                        if tool_schemas
                        else self.llm.astream(model_messages)
                    )
                    async for event in stream:
                        if event.text_delta:
                            emitted_text = True
                            yield AgentEvent(type="text_delta", text=event.text_delta)
                        if event.response:
                            response = event.response
                    break
                except Exception as exc:  # noqa: BLE001 - provider errors become turn error events.
                    # 分支 A：上下文超限（优先判定，因为部分厂商会返回 400）→ 最多触发 1 次被动强压
                    if (
                        not emitted_text
                        and is_context_overflow(exc)
                        and self.context is not None
                        and not reactive_compacted
                    ):
                        reactive_compacted = True
                        forced_view = await self.context.prepare(
                            request_messages, tools=tool_schemas, force=True
                        )
                        if forced_view.compacted:
                            model_messages = repair_tool_pairs(forced_view.messages)
                            retry_attempt = 0
                            self._checkpoint()
                            yield AgentEvent(
                                type="context_compacted",
                                metadata={
                                    "tokens_before": forced_view.tokens_before,
                                    "tokens_after": forced_view.tokens_after,
                                    "summarized_messages": forced_view.summarized_messages,
                                    "reactive": True,
                                },
                            )
                            continue

                    # 分支 B：临时性故障（429 / >=500 / 超时断连）且尚未向终端吐字 → 指数退避有限重试
                    if (
                        not emitted_text
                        and is_retryable_error(exc)
                        and retry_attempt < self.retry_policy.max_retries
                    ):
                        retry_attempt += 1
                        delay = self.retry_policy.compute_delay(
                            retry_attempt,
                            retry_after=extract_retry_after(exc),
                        )
                        yield AgentEvent(
                            type="retry",
                            text=(
                                f"Retrying request ({retry_attempt}/{self.retry_policy.max_retries}) "
                                f"in {delay:.1f}s: {exc}"
                            ),
                            metadata={
                                "attempt": retry_attempt,
                                "max_retries": self.retry_policy.max_retries,
                                "delay_seconds": delay,
                            },
                        )
                        if delay > 0:
                            await asyncio.sleep(delay)
                        continue

                    # 分支 C：不可重试错误 / 重试耗尽 / 已吐字中途断流 → 优雅转为 error 事件结束
                    yield AgentEvent(type="error", text=f"Model request failed: {exc}")
                    return

            if response is None:
                yield AgentEvent(type="error", text="Model stream ended without a final response.")
                return

            assistant_message = response.as_assistant_message()
            if self.context:
                self.context.record_usage(
                    dict(response.usage or {}),
                    [*model_messages, assistant_message],
                    tools=tool_schemas,
                )

            self.messages.append(assistant_message)
            self._checkpoint()

            # 输出截断恢复（FinishReason.LENGTH）
            # 备注：这里只做内层恢复（无工具时续写最多 3 次；有工具时拦截不执行），
            # 不做 CC 的第一层 EscalateTokens（临时把 max_tokens 拉高到 64K 重发），原因：
            # 1) 我们支持多款 OpenAI 兼容模型，各模型硬上限不统一（如 8K/16K），盲目拉高易报 400；
            # 2) 我们默认未像 CC 那样人为把 max_tokens 压低到 8K；
            # 3) 续写可保留已生成内容，不会浪费双倍 output tokens。
            if not response.tool_calls:
                if (
                    response.finish_reason == FinishReason.LENGTH
                    and output_recovery_count < _MAX_OUTPUT_RECOVERY_ATTEMPTS
                ):
                    output_recovery_count += 1
                    self.messages.append(Message.user(_OUTPUT_RECOVERY_PROMPT))
                    self._checkpoint()
                    request_messages = list(self.messages)
                    continue

                yield AgentEvent(
                    type="turn_completed",
                    metadata={
                        "model": response.model,
                        "finish_reason": response.finish_reason.value,
                        "usage": dict(response.usage or {}),
                    },
                )
                return

            output_recovery_count = 0
            if response.finish_reason == FinishReason.LENGTH:
                async for event in self._reject_truncated_tool_calls(response.tool_calls):
                    yield event
            else:
                async for event in self._execute_tool_calls(response.tool_calls):
                    yield event
            request_messages = list(self.messages)

        yield AgentEvent(
            type="error",
            text=f"Stopped after {self.max_tool_iterations} tool iterations to prevent an infinite loop.",
        )

    async def _reject_truncated_tool_calls(self, calls: list[ToolCall]) -> AsyncIterator[AgentEvent]:
        """拦截输出被截断时的 tool_calls：不真执行（防写坏文件），直接回传错误让模型重发。"""
        for call in calls:
            yield AgentEvent(
                type="tool_call_started",
                metadata={"tool_call_id": call.id, "tool_name": call.name, "arguments": call.arguments},
            )
            error_text = (
                f"Error: Tool call '{call.name}' was not executed because the response hit the "
                "output token limit and its arguments may be truncated. Re-issue the tool call "
                "with complete or smaller arguments."
            )
            self.messages.append(
                Message(
                    role="tool",
                    content=error_text,
                    tool_call_id=call.id,
                    metadata={"tool_name": call.name, "arguments": call.arguments, "is_error": True},
                )
            )
            self._checkpoint()
            yield AgentEvent(
                type="tool_call_completed",
                text=error_text,
                metadata={
                    "tool_call_id": call.id,
                    "tool_name": call.name,
                    "is_error": True,
                },
            )

    async def _execute_tool_calls(self, calls: list[ToolCall]) -> AsyncIterator[AgentEvent]:
        """Execute model-requested tools and append their observations to history."""
        # 按 CC 连续段切分：相邻只读工具（read/grep/find/ls）组内并发，写工具（write/edit）与 bash 独占串行；
        # 既保住跨写操作的前后因果顺序，又吃满混合批次里的局部并发提速。
        for is_parallel, batch in self.tools.partition_tool_calls(calls):
            if is_parallel and len(batch) > 1:
                for call in batch:
                    yield AgentEvent(
                        type="tool_call_started",
                        metadata={"tool_call_id": call.id, "tool_name": call.name, "arguments": call.arguments},
                    )
                results = await self.tools.execute_batch(batch)
                for call, result in zip(batch, results, strict=True):
                    yield self._record_tool_result(call, result)
                continue

            for call in batch:
                yield AgentEvent(
                    type="tool_call_started",
                    metadata={"tool_call_id": call.id, "tool_name": call.name, "arguments": call.arguments},
                )
                result = await self.tools.execute(call)
                yield self._record_tool_result(call, result)

    def _record_tool_result(self, call: ToolCall, result: ToolResult) -> AgentEvent:
        """Append one tool observation to history, checkpoint, and build its completion event."""
        tool_metadata = {"tool_name": call.name, "arguments": call.arguments, **result.metadata}
        # 添加 is_error 给cc的api用
        if result.is_error:
            tool_metadata["is_error"] = True
        self.messages.append(
            Message(
                role="tool",
                content=result.content,
                tool_call_id=call.id,
                metadata=tool_metadata,
            )
        )
        self._checkpoint()
        return AgentEvent(
            type="tool_call_completed",
            text=result.content,
            metadata={
                "tool_call_id": call.id,
                "tool_name": call.name,
                "is_error": result.is_error,
                **result.metadata,
            },
        )
