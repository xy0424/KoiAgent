"""Backend entry point: newline-delimited JSON-RPC 2.0 over stdio."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any, TextIO

from pydantic import ValidationError

from koi_agent.agent import AnsweringAgent
from koi_agent.agent.coding import CodingAgent
from koi_agent.context import load_context_config
from koi_agent.llm import LLMClient, load_llm_config, load_memory_llm_config
from koi_agent.rpc.desktop import DESKTOP_METHODS, DesktopAgent, handle_desktop
from koi_agent.rpc.protocol import (
    AgentEvent,
    RpcError,
    RpcNotification,
    RpcRequest,
    RpcResponse,
)
from koi_agent.rpc.sessions import SESSION_METHODS, SessionAgent, handle_session


class StdioRpcServer:
    """Serve one local frontend through stdin/stdout without polluting stdout logs."""

    def __init__(self, agent: AnsweringAgent, *, stdin: TextIO, stdout: TextIO) -> None:
        self._agent = agent
        self._stdin = stdin
        self._stdout = stdout
        self._is_running = True

    async def run(self) -> None:
        """Process newline-delimited requests until EOF or a shutdown request."""
        while self._is_running:
            line = await asyncio.to_thread(self._stdin.readline)
            if not line:
                return
            try:
                request = RpcRequest.model_validate_json(line)
            except ValidationError as exc:
                self._write(RpcResponse(id=0, error=RpcError(code=-32600, message=str(exc))))
                continue
            await self._handle(request)


    async def _handle(self, request: RpcRequest) -> None:
        if request.method == "initialize":
            #初始化一个空的coding_agent
            result: dict[str, Any] = {"status": "ready"}
            if isinstance(self._agent, SessionAgent):
                result["session"] = self._agent.session_info()
                capabilities = list(SESSION_METHODS)
                if isinstance(self._agent, DesktopAgent):
                    capabilities.extend(DESKTOP_METHODS)
                result["capabilities"] = capabilities
            self._write(RpcResponse(id=request.id, result=result))
            return
        if request.method == "shutdown":
            self._write(RpcResponse(id=request.id, result={"status": "stopped"}))
            self._is_running = False
            return
        if request.method in SESSION_METHODS:
            self._write(await handle_session(self._agent, request))
            return
        if request.method in DESKTOP_METHODS:
            self._write(await handle_desktop(self._agent, request))
            return
        if request.method != "prompt":
            self._write(RpcResponse(id=request.id, error=RpcError(code=-32601, message="Unknown method.")))
            return

        prompt = request.params.get("text")
        if not isinstance(prompt, str) or not prompt.strip():
            self._write(RpcResponse(id=request.id, error=RpcError(code=-32602, message="params.text must be non-empty.")))
            return

        self._write(RpcResponse(id=request.id, result={"accepted": True}))
        try:
            async for event in self._agent.answer(prompt):
                self._write(RpcNotification(params=event))
        except Exception as exc:  # noqa: BLE001 - provider SDK errors must reach the frontend.
            self._write(RpcNotification(params=AgentEvent(type="error", text=str(exc))))

    def _write(self, message: RpcResponse | RpcNotification) -> None:
        self._stdout.write(json.dumps(message.model_dump(mode="json"), ensure_ascii=False) + "\n")
        self._stdout.flush()


def build_server(config_path: Path, *, workspace: Path | None = None) -> StdioRpcServer:
    """Construct the backend's dependency graph at process startup."""
    llm_config = load_llm_config(config_path)
    memory_llm_config = load_memory_llm_config(config_path)
    # 目前这里是我要先cd到我的路径中再去启动coding agent
    agent = CodingAgent(
        workspace=(workspace if workspace is not None else Path.cwd()),
        llm=LLMClient(llm_config),
        memory_llm=LLMClient(memory_llm_config) if memory_llm_config is not None else None,
        context_config=load_context_config(config_path),
    )
    return StdioRpcServer(agent, stdin=sys.stdin, stdout=sys.stdout)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Code Agent stdio JSON-RPC server")
    parser.add_argument("--config", type=Path, default=Path("config/agent.toml"))
    parser.add_argument("--workspace", type=Path, default=None)
    return parser.parse_args()


def main() -> None:
    # JSON-RPC is UTF-8 JSONL regardless of the Windows console code page.
    # 把标准输入和标准输出统一设置为 UTF-8 编码
    for stream in (sys.stdin, sys.stdout):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="strict")
    args = parse_args()
    try:
        asyncio.run(build_server(args.config, workspace=args.workspace).run())
    except ValueError as exc:
        print(f"Backend configuration error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
