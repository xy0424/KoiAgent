"""Session RPC capability, parameter validation, and response mapping."""

import asyncio
from typing import Any, Protocol, runtime_checkable

from .protocol import RpcError, RpcRequest, RpcResponse

SESSION_METHODS = ("session/save", "session/list", "session/load")


@runtime_checkable
class SessionAgent(Protocol):
    """Session operations exposed by the application facade."""

    def session_info(self) -> dict[str, Any]: ...

    def save_session(self) -> dict[str, Any]: ...

    def load_session(self, session_id: str) -> dict[str, Any]: ...

    def list_sessions(self) -> list[dict[str, Any]]: ...


async def handle_session(agent: object, request: RpcRequest) -> RpcResponse:
    """Execute one session request without coupling storage to the transport."""
    if not isinstance(agent, SessionAgent):
        return RpcResponse(
            id=request.id, error=RpcError(code=-32601, message="Sessions are not supported.")
        )
    session_id = request.params.get("session_id")
    if request.method == "session/load" and (
        not isinstance(session_id, str) or not session_id.strip()
    ):
        return RpcResponse(
            id=request.id,
            error=RpcError(code=-32602, message="params.session_id must be a non-empty string."),
        )
    try:
        if request.method == "session/list":
            result = {"sessions": await asyncio.to_thread(agent.list_sessions)}
        elif request.method == "session/save":
            result = {"session": await asyncio.to_thread(agent.save_session)}
        elif request.method == "session/load":
            result = {"session": await asyncio.to_thread(agent.load_session, session_id)}
        else:
            return RpcResponse(
                id=request.id, error=RpcError(code=-32601, message="Unknown method.")
            )
    except (ValueError, OSError):
        return RpcResponse(
            id=request.id,
            error=RpcError(
                code=-32001,
                message="Session operation failed; check the ID, file, and workspace.",
            ),
        )
    return RpcResponse(id=request.id, result=result)
