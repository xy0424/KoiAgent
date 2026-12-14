"""Error classification, retry backoff, and tool-pair repair for the Agent ReAct loop."""

from __future__ import annotations

import random
import re
from collections.abc import Sequence
from dataclasses import dataclass

from koi_agent.llm.models import Message, ToolCall

# ── 1. 上下文超限识别关键词（兼容 OpenAI / Anthropic / 第三方兼容网关）──
_CONTEXT_OVERFLOW_MARKERS = (
    "context_length_exceeded",
    "maximum context length",
    "prompt is too long",
    "prompt_too_long",
    "input is too long",
    "too many tokens",
    "context window",
)

# ── 2. 确定性不可重试错误（欠费 / 额度耗尽 / 鉴权失败等，命中后立刻报错不白等）──
_NON_RETRYABLE_PATTERN = re.compile(
    r"insufficient_quota|quota exceeded|available balance|out of budget|billing|"
    r"invalid_api_key|invalid api key|authentication fails|unauthorized|permission_denied|permission denied",
    re.IGNORECASE,
)

# ── 3. 网络与传输层临时抖动关键词 ──
_RETRYABLE_PATTERN = re.compile(
    r"overloaded|rate.?limit|too many requests|service.?unavailable|server.?error|"
    r"internal.?error|connection.?error|connection.?refused|connection.?lost|"
    r"timed?\s*out|timeout|socket hang up|peer closed connection|remote protocol error",
    re.IGNORECASE,
)

_RETRYABLE_EXCEPTION_NAMES = (
    "Timeout",
    "Connection",
    "RateLimit",
    "InternalServer",
    "ServiceUnavailable",
    "Overloaded",
)


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """有限重试与指数退避配置（每次新 LLM 请求都会重置计数，从 base_delay 重新起算）。"""

    max_retries: int = 3
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 30.0
    jitter: float = 0.2

    def compute_delay(self, attempt: int, *, retry_after: float | None = None) -> float:
        """计算第 attempt 次重试（1-based）前的等待秒数。"""
        # 优先听服务端 Retry-After 响应头，但仍受 max_delay_seconds 封顶防卡死
        if retry_after is not None and retry_after > 0:
            return min(retry_after, self.max_delay_seconds)

        # 指数退避：1s -> 2s -> 4s
        nominal = self.base_delay_seconds * (2 ** max(0, attempt - 1))
        if self.jitter > 0 and nominal > 0:
            delta = nominal * self.jitter
            nominal += random.uniform(-delta, delta)
        return max(0.0, min(nominal, self.max_delay_seconds))


def _extract_status_code(exc: BaseException) -> int | None:
    """兼容 OpenAI / Anthropic / httpx 异常，提取 HTTP 状态码而不强依赖具体 SDK。"""
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status
    response = getattr(exc, "response", None)
    resp_status = getattr(response, "status_code", None)
    return resp_status if isinstance(resp_status, int) else None


def extract_retry_after(exc: BaseException) -> float | None:
    """从 HTTP 响应头提取 Retry-After 秒数（如果有的话）。"""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if headers is None or not hasattr(headers, "get"):
        return None
    raw = headers.get("retry-after") or headers.get("Retry-After")
    if raw is None:
        return None
    try:
        seconds = float(str(raw).strip())
    except ValueError:
        return None
    return seconds if seconds > 0 else None


def is_context_overflow(exc: BaseException) -> bool:
    """判断异常是否属于“输入上下文超长”，用于触发二级被动压缩（ReactiveCompact）。"""
    if _extract_status_code(exc) == 413:
        return True
    text = str(exc).lower()
    return any(marker in text for marker in _CONTEXT_OVERFLOW_MARKERS)


def is_retryable_error(exc: BaseException) -> bool:
    """判断异常是否属于可重试的临时性故障（429 / >=500 含 529 / 网络超时断连）。"""
    text = str(exc)
    # 1. 先排除明确不可重试的欠费/鉴权错
    if _NON_RETRYABLE_PATTERN.search(text):
        return False

    # 2. 按 HTTP 状态码判定
    status = _extract_status_code(exc)
    if status is not None:
        if status in {400, 401, 403, 404, 422}:
            return False
        if status == 429 or status >= 500:
            return True

    # 3. 无状态码时（例如网络超时/断连），按异常类名与报错文本判定
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    exc_name = type(exc).__name__
    if any(token in exc_name for token in _RETRYABLE_EXCEPTION_NAMES):
        return True
    return bool(_RETRYABLE_PATTERN.search(text))


def repair_tool_pairs(messages: Sequence[Message]) -> list[Message]:
    """发请求前的工具配对自愈：补齐悬空 tool_calls、丢弃孤儿/重复 tool 消息，防 API 400。"""
    repaired: list[Message] = []
    pending: dict[str, ToolCall] = {}

    def flush_pending() -> None:
        """把还没收到结果的悬空 tool_calls 用错误占位消息闭合。"""
        for call in pending.values():
            repaired.append(
                Message(
                    role="tool",
                    content="Error: Tool call did not complete before the next message.",
                    tool_call_id=call.id,
                    metadata={"tool_name": call.name, "is_error": True, "interrupted": True},
                )
            )
        pending.clear()

    for message in messages:
        if message.role == "tool":
            # 只有匹配到当前待闭合 call.id 的 tool 消息才保留；孤儿或重复的一律丢弃
            if message.tool_call_id and message.tool_call_id in pending:
                repaired.append(message)
                del pending[message.tool_call_id]
            continue

        # 遇到下一条非 tool 消息前，先把上一轮未闭合的 tool_calls 补齐
        if pending:
            flush_pending()

        repaired.append(message)
        if message.role == "assistant":
            for call in message.tool_calls:
                if call.id and call.id not in pending:
                    pending[call.id] = call

    # 扫描到末尾如果仍有悬空 tool_calls，同样闭合
    if pending:
        flush_pending()
    return repaired
