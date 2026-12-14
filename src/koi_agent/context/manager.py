"""Context budgeting and summary-based compaction for one Agent conversation."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from koi_agent.llm.models import Message

from .config import ContextConfig
from .models import ContextModel, ContextState, ContextView
from .prompt import (
    SUMMARIZATION_PROMPT_TEMPLATE,
    SUMMARIZATION_SYSTEM_PROMPT,
    SUMMARY_MESSAGE_PREFIX,
)

LOCAL_ESTIMATE_SAFETY_FACTOR = 4 / 3
DEFAULT_BYTES_PER_TOKEN = 4
JSON_BYTES_PER_TOKEN = 2


class ContextManager:
    """Keep raw history while estimating a bounded model-facing conversation view."""

    def __init__(self, llm: ContextModel, config: ContextConfig | None = None) -> None:
        self._llm = llm
        self._config = config or ContextConfig()
        self._summary = ""
        self._compacted_message_count = 0
        self._last_usage_context_tokens: int | None = None
        self._last_usage_messages: list[Message] | None = None
        self._last_usage_tools_key: tuple[str, ...] | None = None

    @property
    def summary(self) -> str:
        """Return the latest summary retained for the next model-facing view."""
        return self._summary

    def export_state(self) -> ContextState:
        """Return the summary and coverage needed to resume without re-summarizing."""
        return ContextState(
            summary=self._summary,
            compacted_message_count=self._compacted_message_count,
        )

    def restore_state(self, state: ContextState, messages: Sequence[Message]) -> None:
        """Restore compaction over raw history; runtime usage estimates start fresh."""
        conversation = [message for message in messages if message.role != "system"]
        count = state.compacted_message_count
        # 检查摘要覆盖的消息数不能超过实际会话消息数。
        if count > len(conversation):
            raise ValueError("Summary coverage exceeds the restored conversation.")
        if count and count < len(conversation) and conversation[count].role != "user":
            raise ValueError("Summary coverage must end before a user message.")
        self._summary = state.summary
        self._compacted_message_count = count
        self._clear_usage_anchor()

    def _clear_usage_anchor(self) -> None:
        self._last_usage_context_tokens = None
        self._last_usage_messages = None
        self._last_usage_tools_key = None

    def record_usage(
        self,
        usage: dict[str, int] | None,
        messages: Sequence[Message],
        *,
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> None:
        """Anchor future estimates to the latest provider-reported context size.

        `messages` must represent the complete post-response view (the request
        messages plus the assistant reply covered by `output_tokens`). On the
        next request, only messages appended after this view are estimated.
        """
        if not usage:
            return
        context_tokens = self._context_tokens_from_usage(usage)
        if context_tokens <= 0:
            return
        self._last_usage_context_tokens = context_tokens
        self._last_usage_messages = [message.model_copy(deep=True) for message in messages]
        self._last_usage_tools_key = self._tools_key(tools)

    async def prepare(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[dict[str, Any]] | None = None,
        force: bool = False,
    ) -> ContextView:
        """Build a model view and summarize the oldest unsummarized messages if necessary."""
        # 构建本子的prompt
        view = self._build_view(messages)
        tokens_before = self.estimate_tokens(view, tools=tools)
        # 不需要压缩直接返回（被动压缩传 force=True 时跳过本地估算阈值检查）
        if not force and not self._should_compact(tokens_before):
            return ContextView(messages=view, tokens_before=tokens_before, tokens_after=tokens_before)
        # 需要压缩进行后续流程
        conversation = [message for message in messages if message.role != "system"]
        keep_start = self._keep_start_index(conversation)
        if force and keep_start <= self._compacted_message_count:
            # 极端兜底：强制被动压缩时，如果按 keep_recent_tokens（默认 20K）切不出新的旧轮次
            # （例如刚做过主动压缩留了 20K、但因估算偏小或模型窗口较小发出去依然报超限），
            # 则不再死守 20K，降级为只保留最后 1 轮 user 对话，把前面所有已结束轮次全压进摘要。
            for i in range(len(conversation) - 1, self._compacted_message_count, -1):
                if conversation[i].role == "user":
                    keep_start = i
                    break
        if keep_start <= self._compacted_message_count:
            return ContextView(messages=view, tokens_before=tokens_before, tokens_after=tokens_before)

        messages_to_summarize = conversation[self._compacted_message_count : keep_start]
        summary = await self._summarize(messages_to_summarize)
        if not summary:
            return ContextView(messages=view, tokens_before=tokens_before, tokens_after=tokens_before)

        self._summary = summary
        self._compacted_message_count = keep_start
        self._clear_usage_anchor()
        compacted_view = self._build_view(messages)
        tokens_after = self.estimate_tokens(compacted_view, tools=tools)
        return ContextView(
            messages=compacted_view,
            compacted=True,
            tokens_before=tokens_before,
            tokens_after=tokens_after,
            summarized_messages=len(messages_to_summarize),
        )

    def estimate_tokens(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> int:
        """Estimate context tokens using an exact usage anchor when it is append-only.

        Without an anchor, message content is estimated by type and padded by 4/3
        to avoid triggering compaction too late. JSON file results use a denser
        two-bytes-per-token estimate, matching the reference implementation.
        """
        message_list = list(messages)
        # 将所有tools得tool.schema()转化为json格式，但是这里有个问题为什么每轮都要重新去获取一下实际上只需要在第一次的时候把这个变量命名就好了？这里是一个可优化的点后续看看要不要优化
        # 仅仅用来对比上次工具和这次工具是否一样 不一样就走粗估计，一样就分段估计
        tools_key = self._tools_key(tools)
        if self._can_extend_usage_anchor(message_list, tools_key):
            assert self._last_usage_context_tokens is not None
            assert self._last_usage_messages is not None
            suffix = message_list[len(self._last_usage_messages) :]
            if not suffix:
                return self._last_usage_context_tokens
            return self._last_usage_context_tokens + self._rough_estimate(suffix)
        return self._rough_estimate(message_list, tools=tools)
    # 粗略估计用量
    def _rough_estimate(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> int:
        raw_tokens = sum(self._message_estimate(message) for message in messages)
        if tools:
            raw_tokens += len(
                json.dumps(list(tools), ensure_ascii=False, sort_keys=True)
            ) / DEFAULT_BYTES_PER_TOKEN
        return max(1, math.ceil(raw_tokens * LOCAL_ESTIMATE_SAFETY_FACTOR))
    # 估计我们的每条消息的token消耗
    @classmethod
    def _message_estimate(cls, message: Message) -> float:
        divisor = cls._result_bytes_per_token(message)
        total = len(message.content) / divisor
        for call in message.tool_calls:
            total += (
                len(call.name) + len(json.dumps(call.arguments, ensure_ascii=False))
            ) / DEFAULT_BYTES_PER_TOKEN
        return total
    # JSON 类文件的工具结果按每 2 个字符估算 1 个 token，其余正文按每 4 个字符估算 1 个 token。
    @staticmethod
    def _result_bytes_per_token(message: Message) -> int:
        if message.role != "tool":
            return DEFAULT_BYTES_PER_TOKEN
        raw_path = message.metadata.get("path")
        if isinstance(raw_path, str) and Path(raw_path).suffix.lower() in {
            ".json",
            ".jsonl",
            ".jsonc",
        }:
            return JSON_BYTES_PER_TOKEN
        return DEFAULT_BYTES_PER_TOKEN
    # 传入的参数是 所有工具的tool.schema()
    @staticmethod
    def _tools_key(tools: Sequence[dict[str, Any]] | None) -> tuple[str, ...]:
        if not tools:
            return ()
        return tuple(json.dumps(tool, ensure_ascii=False, sort_keys=True) for tool in tools)
    # 判断上次的用量能不能沿用
    def _can_extend_usage_anchor(
        self, messages: list[Message], tools_key: tuple[str, ...]
    ) -> bool:
        # 一个是上次发送的消息是怎样的一个是上次发送的实际token是怎样的？
        if self._last_usage_context_tokens is None or self._last_usage_messages is None:
            return False
        # 判断这次的和上次的是不是一样的
        if self._last_usage_tools_key != tools_key:
            return False
        baseline = self._last_usage_messages
        return len(messages) >= len(baseline) and messages[: len(baseline)] == baseline

    @staticmethod
    def _context_tokens_from_usage(usage: dict[str, int]) -> int:
        if (context_tokens := usage.get("context_tokens", 0)) > 0:
            return int(context_tokens)
        total = int(usage.get("input_tokens", 0) or 0) + int(
            usage.get("output_tokens", 0) or 0
        )
        # Anthropic reports cache input separately; OpenAI-compatible adapters
        # normalize prompt_tokens as already including cached input.
        return total + int(usage.get("cache_creation_tokens", 0) or 0) + int(
            usage.get("cache_read_tokens", 0) or 0
        )

    def _should_compact(self, tokens: int) -> bool:
        return self._config.enabled and tokens >= self._config.compact_at_tokens

    #构建交给大模型的prompt，拿出系统消息 一般只有头部有，拿到交流信息，对于交流信息只去位压缩的那部分 如果有压缩的就把压缩的摘要放中间后续交流放后面
    def _build_view(self, messages: Sequence[Message]) -> list[Message]:
        system_messages = [message for message in messages if message.role == "system"]
        conversation = [message for message in messages if message.role != "system"]
        retained = conversation[self._compacted_message_count :]
        if not self._summary:
            return [*system_messages, *retained]
        summary_message = Message.user(SUMMARY_MESSAGE_PREFIX + self._summary)
        return [*system_messages, summary_message, *retained]
    #  去寻找要压缩的位置 保证不会从工具调用和工具结果中间断开
    def _keep_start_index(self, messages: Sequence[Message]) -> int:
        """Choose a recent suffix, extending it to include its initiating user message.

        The recent-token budget is a target: keeping a whole user turn takes
        priority over the budget. Returning the compacted boundary tells prepare
        that there are no complete older turns available for a new summary.
        """
        total = 0
        start = len(messages)
        while start > self._compacted_message_count and total < self._config.keep_recent_tokens:
            start -= 1
            total += self.estimate_tokens([messages[start]])

        # No retained messages (e.g. empty input or an already fully covered history).
        if start == len(messages):
            return start

        # Check the retained message itself, so the user's question stays with
        # its assistant replies and tool results on the retained side of the cut.
        while start > self._compacted_message_count and messages[start].role != "user":
            start -= 1
        return start

    async def _summarize(self, messages: Sequence[Message]) -> str:
        transcript = self._format_transcript(messages)
        prompt = SUMMARIZATION_PROMPT_TEMPLATE.format(
            previous_summary=self._summary or "(none)",
            conversation=transcript,
        )
        response = await self._llm.achat(
            [Message.system(SUMMARIZATION_SYSTEM_PROMPT), Message.user(prompt)], tools=[]
        )
        return self._extract_summary(response.text)

    @staticmethod
    def _extract_summary(content: str) -> str:
        """Read the summary envelope, accepting plain text when tags are omitted."""
        # Tolerate older prompt formats without retaining analysis in the next context.
        content = re.sub(r"<analysis>.*?</analysis>", "", content, flags=re.DOTALL)
        match = re.search(r"<summary>(.*?)</summary>", content, flags=re.DOTALL)
        return (match.group(1) if match else content).strip()
    # 把所有的内容转换成字符串
    @staticmethod
    def _format_transcript(messages: Sequence[Message]) -> str:
        blocks: list[str] = []
        for message in messages:
            block = f"<{message.role}>\n{message.content}"
            if message.tool_calls:
                calls = [
                    {"id": call.id, "name": call.name, "arguments": call.arguments}
                    for call in message.tool_calls
                ]
                block += "\nTool calls: " + json.dumps(calls, ensure_ascii=False)
            if message.tool_call_id:
                block += f"\nTool call id: {message.tool_call_id}"
            blocks.append(block + f"\n</{message.role}>")
        return "\n\n".join(blocks)

