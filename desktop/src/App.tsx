import React, { useCallback, useEffect, useState } from "react";
import { ChatCanvas } from "./components/ChatCanvas";
import { MemoryDrawer } from "./components/MemoryDrawer";
import { Sidebar } from "./components/Sidebar";
import type {
  AgentEventPayload,
  ChatTurnItem,
  MemoryListResponse,
  MemoryReadResponse,
  SessionMeta,
  StoredMessage,
  ToolCallItem,
} from "./types";

function uid(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function hydrateStoredMessages(rawMessages: StoredMessage[]): ChatTurnItem[] {
  const turns: ChatTurnItem[] = [];
  const toolIndex = new Map<string, ToolCallItem>();

  for (const msg of rawMessages) {
    if (msg.role === "user") {
      turns.push({ id: uid(), role: "user", content: msg.content });
    } else if (msg.role === "assistant") {
      const toolCalls: ToolCallItem[] = (msg.tool_calls || []).map((call) => {
        const item: ToolCallItem = {
          id: call.id,
          name: call.name,
          arguments: call.arguments,
          status: "done",
        };
        toolIndex.set(call.id, item);
        return item;
      });
      turns.push({
        id: uid(),
        role: "assistant",
        content: msg.content,
        toolCalls,
      });
    } else if (msg.role === "tool" && msg.tool_call_id) {
      const matched = toolIndex.get(msg.tool_call_id);
      if (matched) {
        matched.result = msg.content;
        matched.isError = msg.content.startsWith("Error:");
        matched.status = matched.isError ? "error" : "done";
      }
    }
  }
  return turns;
}

export default function App() {
  const [projects, setProjects] = useState<string[]>([]);
  const [activeWorkspace, setActiveWorkspace] = useState<string>("");
  const [sessions, setSessions] = useState<SessionMeta[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string>("");
  const [messages, setMessages] = useState<ChatTurnItem[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [memoryOpen, setMemoryOpen] = useState(false);
  const [memoryData, setMemoryData] = useState<MemoryListResponse>({
    enabled: true,
    memory_dir: null,
    entrypoint: "",
    items: [],
  });

  const refreshSessions = useCallback(async () => {
    const res = await window.codeAgent.rpc<{ sessions: SessionMeta[] }>("session/list");
    setSessions(res.sessions || []);
  }, []);

  const refreshMemories = useCallback(async () => {
    try {
      const res = await window.codeAgent.rpc<MemoryListResponse>("memory/list");
      setMemoryData(res);
    } catch {
      // Ignore if memory is disabled
    }
  }, []);

  // Bootstrap on mount
  useEffect(() => {
    let cancelled = false;
    async function boot() {
      try {
        const saved = await window.codeAgent.listProjects();
        if (cancelled) return;
        setProjects(saved);
        if (saved.length === 0) {
          return;
        }
        const init = await window.codeAgent.rpc<{ session?: SessionMeta }>("initialize");
        if (cancelled) return;
        if (init.session) {
          setActiveWorkspace(init.session.workspace);
          setActiveSessionId(init.session.session_id);
        }
        await Promise.all([refreshSessions(), refreshMemories()]);
      } catch (err) {
        if (!cancelled) {
          setMessages([
            {
              id: uid(),
              role: "notice",
              noticeKind: "error",
              content: `连接后端失败：${err instanceof Error ? err.message : String(err)}`,
            },
          ]);
        }
      }
    }
    boot();
    return () => {
      cancelled = true;
    };
  }, [refreshMemories, refreshSessions]);

  // Listen to streamed JSON-RPC notifications
  useEffect(() => {
    const offEvent = window.codeAgent.onEvent((event: AgentEventPayload) => {
      // The backend nests tool data under `metadata`; fall back to top-level fields for old
      // backends so a payload-shape change cannot blank out the transcript again.
      const meta = event.metadata || {};
      const toolName = (meta.tool_name ?? undefined) as string | undefined;
      const toolCallId = (meta.tool_call_id ?? undefined) as string | undefined;
      const toolArguments = (meta.arguments ?? {}) as Record<string, unknown>;

      if (event.type === "text_delta" && event.text) {
        setMessages((prev) => {
          const next = [...prev];
          const last = next[next.length - 1];
          if (last && last.role === "assistant") {
            next[next.length - 1] = { ...last, content: last.content + event.text };
          } else {
            next.push({ id: uid(), role: "assistant", content: event.text || "", toolCalls: [] });
          }
          return next;
        });
      } else if (event.type === "tool_call_started" && toolName) {
        const callItem: ToolCallItem = {
          id: toolCallId || uid(),
          name: toolName,
          arguments: toolArguments,
          status: "running",
        };
        setMessages((prev) => {
          const next = [...prev];
          const last = next[next.length - 1];
          if (last && last.role === "assistant") {
            next[next.length - 1] = {
              ...last,
              toolCalls: [...(last.toolCalls || []), callItem],
            };
          } else {
            next.push({ id: uid(), role: "assistant", content: "", toolCalls: [callItem] });
          }
          return next;
        });
      } else if (event.type === "tool_call_completed") {
        setMessages((prev) =>
          prev.map((turn) => {
            if (turn.role !== "assistant" || !turn.toolCalls?.length) return turn;
            const updatedCalls = turn.toolCalls.map((tc) => {
              if (
                (toolCallId && tc.id === toolCallId) ||
                (!toolCallId && tc.status === "running" && tc.name === toolName)
              ) {
                return {
                  ...tc,
                  result: event.text || "",
                  isError: Boolean(meta.is_error),
                  status: meta.is_error ? ("error" as const) : ("done" as const),
                };
              }
              return tc;
            });
            return { ...turn, toolCalls: updatedCalls };
          })
        );
      } else if (event.type === "context_compacted") {
        const before = meta.tokens_before;
        const after = meta.tokens_after;
        const detail =
          typeof before === "number" && typeof after === "number"
            ? `上下文已自动摘要压缩（${before} → ${after} tokens）`
            : "上下文已自动摘要压缩以释放窗口空间";
        setMessages((prev) => [
          ...prev,
          { id: uid(), role: "notice", noticeKind: "compacted", content: detail },
        ]);
      } else if (event.type === "retry") {
        setMessages((prev) => [
          ...prev,
          {
            id: uid(),
            role: "notice",
            noticeKind: "retry",
            content: event.text || "模型请求暂时受限，正在自动重试…",
          },
        ]);
      } else if (event.type === "error") {
        setIsStreaming(false);
        setMessages((prev) => [
          ...prev,
          {
            id: uid(),
            role: "notice",
            noticeKind: "error",
            content: event.text || "发生未知错误",
          },
        ]);
      } else if (event.type === "turn_completed") {
        setIsStreaming(false);
        refreshSessions().catch(() => {});
        setTimeout(() => {
          refreshMemories().catch(() => {});
        }, 1200);
      }
    });

    const offStderr = window.codeAgent.onStderr((text: string) => {
      setMessages((prev) => [
        ...prev,
        { id: uid(), role: "notice", noticeKind: "error", content: `后端日志：${text}` },
      ]);
    });

    return () => {
      offEvent();
      offStderr();
    };
  }, [refreshMemories, refreshSessions]);

  const showErrorNotice = (prefix: string, err: unknown) => {
    setMessages((prev) => [
      ...prev,
      {
        id: uid(),
        role: "notice",
        noticeKind: "error",
        content: `${prefix}：${err instanceof Error ? err.message : String(err)}`,
      },
    ]);
  };

  const handleSelectProject = async (workspace: string) => {
    if (isStreaming || workspace === activeWorkspace) return;
    try {
      const res = await window.codeAgent.rpc<{
        workspace: string;
        session: SessionMeta;
        sessions: SessionMeta[];
      }>("workspace/open", { workspace });
      setActiveWorkspace(res.workspace);
      setActiveSessionId(res.session.session_id);
      setSessions(res.sessions || []);
      setMessages([]);
      await refreshMemories();
    } catch (err) {
      showErrorNotice("切换项目失败", err);
    }
  };

  const handlePickFolder = async () => {
    const picked = await window.codeAgent.pickFolder();
    if (!picked) return;
    setProjects(picked.projects);
    await handleSelectProject(picked.chosen);
  };

  const handleRemoveProject = async (targetPath: string) => {
    const updated = await window.codeAgent.removeProject(targetPath);
    setProjects(updated);
    if (targetPath === activeWorkspace) {
      if (updated.length > 0) {
        await handleSelectProject(updated[0]);
      } else {
        setActiveWorkspace("");
        setActiveSessionId("");
        setSessions([]);
        setMessages([]);
        setMemoryOpen(false);
        setMemoryData({ enabled: true, memory_dir: null, entrypoint: "", items: [] });
      }
    }
  };

  const handleNewSession = async () => {
    if (isStreaming) return;
    try {
      const res = await window.codeAgent.rpc<{ session: SessionMeta }>("session/new");
      setActiveSessionId(res.session.session_id);
      setMessages([]);
      await refreshSessions();
    } catch (err) {
      showErrorNotice("新建对话失败", err);
    }
  };

  const handleSelectSession = async (sessionId: string) => {
    if (isStreaming || sessionId === activeSessionId) return;
    try {
      const res = await window.codeAgent.rpc<{ session: SessionMeta }>("session/load", {
        session_id: sessionId,
      });
      const history = await window.codeAgent.rpc<{ messages: StoredMessage[] }>("session/messages");
      setActiveSessionId(res.session.session_id);
      setMessages(hydrateStoredMessages(history.messages || []));
    } catch (err) {
      showErrorNotice("加载历史会话失败", err);
    }
  };

  const handleSend = async (text: string) => {
    setMessages((prev) => [
      ...prev,
      { id: uid(), role: "user", content: text },
      { id: uid(), role: "assistant", content: "", toolCalls: [] },
    ]);
    setIsStreaming(true);
    try {
      await window.codeAgent.rpc("prompt", { text });
    } catch (err) {
      setIsStreaming(false);
      setMessages((prev) => [
        ...prev,
        {
          id: uid(),
          role: "notice",
          noticeKind: "error",
          content: err instanceof Error ? err.message : String(err),
        },
      ]);
    }
  };

  const handleToggleMemoryEnabled = async (enabled: boolean) => {
    if (isStreaming) return;
    try {
      const res = await window.codeAgent.rpc<MemoryListResponse>("memory/set_enabled", {
        enabled,
      });
      setMemoryData(res);
    } catch (err) {
      showErrorNotice("切换长期记忆开关失败", err);
    }
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#f8f9fa]">
      <Sidebar
        projects={projects}
        activeWorkspace={activeWorkspace}
        sessions={sessions}
        activeSessionId={activeSessionId}
        isBusy={isStreaming}
        onPickFolder={handlePickFolder}
        onSelectProject={handleSelectProject}
        onRemoveProject={handleRemoveProject}
        onNewSession={handleNewSession}
        onSelectSession={handleSelectSession}
      />

      <ChatCanvas
        workspace={activeWorkspace}
        messages={messages}
        isStreaming={isStreaming}
        memoryEnabled={memoryData.enabled}
        memoryCount={memoryData.items.length}
        memoryOpen={memoryOpen}
        onPickFolder={handlePickFolder}
        onToggleMemory={() => {
          if (!activeWorkspace) return;
          setMemoryOpen((prev) => {
            if (!prev) refreshMemories().catch(() => {});
            return !prev;
          });
        }}
        onSend={handleSend}
      />

      <MemoryDrawer
        open={memoryOpen}
        data={memoryData}
        disabled={isStreaming}
        onClose={() => setMemoryOpen(false)}
        onRefresh={() => {
          refreshMemories().catch(() => {});
        }}
        onToggleEnabled={handleToggleMemoryEnabled}
        onReadFile={(filename) =>
          window.codeAgent.rpc<MemoryReadResponse>("memory/read", { filename })
        }
      />
    </div>
  );
}
