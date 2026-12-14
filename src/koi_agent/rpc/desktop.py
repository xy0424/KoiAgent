"""Desktop UI RPC methods for workspace switching, session history, and memory browsing."""

from __future__ import annotations

import asyncio
from typing import Any, Protocol, runtime_checkable

from .protocol import RpcError, RpcRequest, RpcResponse

DESKTOP_METHODS = (
    "session/new",
    "session/messages",
    "workspace/open",
    "memory/list",
    "memory/read",
    "memory/set_enabled",
)


@runtime_checkable
class DesktopAgent(Protocol):
    """Additional desktop-facing operations exposed by CodingAgent."""

    def new_session(self) -> dict[str, Any]: ...

    def switch_workspace(self, workspace: str) -> dict[str, Any]: ...

    def session_messages(self) -> list[dict[str, Any]]: ...

    def list_memories(self) -> dict[str, Any]: ...

    def read_memory(self, filename: str) -> dict[str, Any]: ...

    def set_memory_enabled(self, enabled: bool) -> dict[str, Any]: ...


async def handle_desktop(agent: object, request: RpcRequest) -> RpcResponse:
    """Handle desktop-specific RPC requests without polluting the core Agent loop."""
    if not isinstance(agent, DesktopAgent):
        return RpcResponse(
            id=request.id,
            error=RpcError(code=-32601, message="Desktop RPC methods are not supported."),
        )
    try:
        if request.method == "session/new":
            result: dict[str, Any] = {"session": await asyncio.to_thread(agent.new_session)}
        elif request.method == "session/messages":
            result = {"messages": await asyncio.to_thread(agent.session_messages)}
        elif request.method == "workspace/open":
            workspace = request.params.get("workspace")
            if not isinstance(workspace, str) or not workspace.strip():
                return RpcResponse(
                    id=request.id,
                    error=RpcError(code=-32602, message="params.workspace must be a non-empty string."),
                )
            result = await asyncio.to_thread(agent.switch_workspace, workspace)
        elif request.method == "memory/list":
            result = await asyncio.to_thread(agent.list_memories)
        elif request.method == "memory/read":
            filename = request.params.get("filename")
            if not isinstance(filename, str) or not filename.strip():
                return RpcResponse(
                    id=request.id,
                    error=RpcError(code=-32602, message="params.filename must be a non-empty string."),
                )
            result = await asyncio.to_thread(agent.read_memory, filename)
        elif request.method == "memory/set_enabled":
            enabled = request.params.get("enabled")
            if not isinstance(enabled, bool):
                return RpcResponse(
                    id=request.id,
                    error=RpcError(code=-32602, message="params.enabled must be a boolean."),
                )
            result = await asyncio.to_thread(agent.set_memory_enabled, enabled)
        else:
            return RpcResponse(
                id=request.id, error=RpcError(code=-32601, message="Unknown method.")
            )
    except (ValueError, OSError) as exc:
        return RpcResponse(id=request.id, error=RpcError(code=-32001, message=str(exc)))
    return RpcResponse(id=request.id, result=result)
