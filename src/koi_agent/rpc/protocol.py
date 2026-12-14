"""JSON-RPC 2.0 wire models shared by the terminal client and backend server."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from koi_agent.agent.events import AgentEvent


class RpcRequest(BaseModel):
    """A JSON-RPC request sent from frontend to backend."""

    jsonrpc: Literal["2.0"] = "2.0"
    id: int
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


class RpcError(BaseModel):
    """A JSON-RPC error payload."""

    code: int
    message: str


class RpcResponse(BaseModel):
    """A JSON-RPC response correlated to one request ID."""

    jsonrpc: Literal["2.0"] = "2.0"
    id: int
    result: dict[str, Any] | None = None
    error: RpcError | None = None


class RpcNotification(BaseModel):
    """A JSON-RPC notification, which intentionally has no request ID."""

    jsonrpc: Literal["2.0"] = "2.0"
    method: Literal["event"] = "event"
    params: AgentEvent
