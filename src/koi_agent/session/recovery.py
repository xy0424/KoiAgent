"""Validate recorded tool pairs and close interrupted calls without executing them."""

from koi_agent.llm.models import Message, ToolCall

# 处理异常的工具调用结果，对于已经调用但是由于打断或者其他原因没有工具调用的结果的情况
def recover_interrupted_tools(messages: list[Message]) -> list[Message]:
    """Return complete API history, marking only an unfinished trailing tool batch.

    A crash may occur after a side effect but before its result was saved. These
    observations say the result is unknown; they never claim that a tool did not
    run, and never automatically repeat an operation.
    """
    pending: dict[str, ToolCall] = {}
    for message in messages:
        if message.role == "tool":
            if message.tool_call_id not in pending:
                raise ValueError("Session contains a tool result without a matching pending call.")
            del pending[message.tool_call_id]
            continue
        if pending:
            raise ValueError("Session has an incomplete tool batch before later messages.")
        if message.role == "assistant":
            for call in message.tool_calls:
                if not call.id or call.id in pending:
                    raise ValueError("Session contains an empty or duplicate tool call ID.")
                pending[call.id] = call

    recovered = list(messages)
    for call in pending.values():
        recovered.append(
            Message(
                role="tool",
                content=(
                    "The previous run stopped before this tool result was recorded. "
                    "The tool may already have executed. Inspect the current state "
                    "before deciding whether to retry."
                ),
                tool_call_id=call.id,
                metadata={"tool_name": call.name, "is_error": True, "interrupted": True},
            )
        )
    return recovered
