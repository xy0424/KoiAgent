import React, { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertCircle,
  ArrowUp,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Folder,
  FolderPlus,
  Loader2,
  RefreshCw,
  Sparkles,
  Terminal,
} from "lucide-react";
import type { ChatTurnItem, ToolCallItem } from "../types";

interface ChatCanvasProps {
  workspace: string;
  messages: ChatTurnItem[];
  isStreaming: boolean;
  memoryEnabled: boolean;
  memoryCount: number;
  memoryOpen: boolean;
  onPickFolder: () => void;
  onToggleMemory: () => void;
  onSend: (text: string) => void;
}

const ToolCard: React.FC<{ tool: ToolCallItem }> = ({ tool }) => {
  const [expanded, setExpanded] = useState(false);

  const summaryArg =
    typeof tool.arguments.path === "string"
      ? tool.arguments.path
      : typeof tool.arguments.command === "string"
        ? tool.arguments.command
        : typeof tool.arguments.pattern === "string"
          ? tool.arguments.pattern
          : "";

  return (
    <div className="my-1.5 overflow-hidden rounded-xl border border-black/[0.07] bg-white text-xs shadow-[0_1px_2px_rgba(0,0,0,0.02)]">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center gap-2 px-3 py-2 text-left transition hover:bg-neutral-50"
      >
        {expanded ? (
          <ChevronDown className="h-3.5 w-3.5 shrink-0 text-neutral-400" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 shrink-0 text-neutral-400" />
        )}
        {tool.status === "running" ? (
          <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-blue-500" />
        ) : tool.status === "error" ? (
          <AlertCircle className="h-3.5 w-3.5 shrink-0 text-red-500" />
        ) : (
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-500" />
        )}
        <span className="font-mono font-semibold text-neutral-800">{tool.name}</span>
        {summaryArg && (
          <span className="truncate font-mono text-neutral-500">{summaryArg}</span>
        )}
      </button>

      {expanded && (
        <div className="space-y-2 border-t border-black/[0.05] bg-neutral-50/70 px-3 py-2.5 font-mono text-[11px]">
          <div>
            <div className="mb-1 font-sans text-[10px] font-semibold uppercase tracking-wide text-neutral-400">
              Arguments
            </div>
            <pre className="max-h-40 overflow-auto rounded-lg bg-white p-2 text-neutral-700 ring-1 ring-black/[0.05]">
              {JSON.stringify(tool.arguments, null, 2)}
            </pre>
          </div>
          {tool.result !== undefined && (
            <div>
              <div className="mb-1 font-sans text-[10px] font-semibold uppercase tracking-wide text-neutral-400">
                Output
              </div>
              <pre
                className={`max-h-60 overflow-auto whitespace-pre-wrap rounded-lg p-2 ring-1 ring-black/[0.05] ${
                  tool.isError ? "bg-red-50 text-red-700" : "bg-white text-neutral-700"
                }`}
              >
                {tool.result || "(empty)"}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export const ChatCanvas: React.FC<ChatCanvasProps> = ({
  workspace,
  messages,
  isStreaming,
  memoryEnabled,
  memoryCount,
  memoryOpen,
  onPickFolder,
  onToggleMemory,
  onSend,
}) => {
  const [draft, setDraft] = useState("");
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isStreaming]);

  const handleSubmit = () => {
    const trimmed = draft.trim();
    if (!trimmed || isStreaming || !workspace) return;
    setDraft("");
    onSend(trimmed);
  };

  return (
    <main className="flex min-w-0 flex-1 flex-col bg-[#f8f9fa]">
      {/* Header */}
      <header className="titlebar-drag flex h-12 shrink-0 items-center justify-between border-b border-black/[0.06] bg-white/80 px-5 backdrop-blur">
        <div className="titlebar-no-drag flex min-w-0 items-center gap-2 text-xs text-neutral-600">
          <Folder className="h-3.5 w-3.5 shrink-0 text-blue-600" />
          <span className="truncate font-mono">{workspace || "未选择项目"}</span>
        </div>

        <button
          type="button"
          disabled={!workspace}
          onClick={onToggleMemory}
          className={`titlebar-no-drag flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition disabled:opacity-40 ${
            memoryOpen
              ? "bg-blue-50 text-blue-700 ring-1 ring-blue-200"
              : "text-neutral-600 hover:bg-black/[0.05] hover:text-neutral-900"
          }`}
        >
          <BookOpen className="h-3.5 w-3.5" />
          <span>长期记忆</span>
          {memoryEnabled ? (
            <span className="rounded-full bg-black/[0.06] px-1.5 py-0.2 text-[10px]">
              {memoryCount}
            </span>
          ) : (
            <span className="rounded-full bg-neutral-200/80 px-1.5 py-0.2 text-[10px] text-neutral-500">
              已关闭
            </span>
          )}
        </button>
      </header>

      {/* Scrollable conversation area */}
      <div className="flex-1 overflow-y-auto px-6 py-6">
        <div className="mx-auto max-w-3xl space-y-5">
          {!workspace ? (
            <div className="flex flex-col items-center justify-center py-28 text-center">
              <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-white shadow-sm ring-1 ring-black/[0.07]">
                <FolderPlus className="h-6 w-6 text-blue-600" />
              </div>
              <h1 className="text-lg font-semibold text-neutral-800">欢迎使用 KoiAgent</h1>
              <p className="mt-1.5 max-w-md text-sm text-neutral-500">
                请先选择一个本地项目文件夹，然后即可开始编码对话、工具执行与跨会话长期记忆。
              </p>
              <button
                type="button"
                onClick={onPickFolder}
                className="mt-6 flex items-center gap-2 rounded-xl bg-[#1f2328] px-5 py-2.5 text-sm font-medium text-white shadow-sm transition hover:bg-neutral-700 active:scale-[0.99]"
              >
                <FolderPlus className="h-4 w-4" />
                <span>打开项目文件夹</span>
              </button>
            </div>
          ) : messages.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-24 text-center">
              <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-white shadow-sm ring-1 ring-black/[0.07]">
                <Sparkles className="h-6 w-6 text-blue-600" />
              </div>
              <h1 className="text-lg font-semibold text-neutral-800">
                KoiAgent 已就绪，随时开始干活
              </h1>
              <p className="mt-1.5 max-w-md text-sm text-neutral-500">
                支持读写代码、并发检索、终端执行、自动上下文压缩，以及跨会话 CC 风格长期记忆。
              </p>
              <div className="mt-6 flex flex-wrap justify-center gap-2">
                {[
                  "帮我梳理这个项目的整体目录和核心架构",
                  "运行一下项目的测试并告诉我结果",
                  "帮我检查最近改动的代码有没有潜在 bug",
                ].map((suggestion) => (
                  <button
                    key={suggestion}
                    type="button"
                    onClick={() => onSend(suggestion)}
                    className="rounded-xl border border-black/[0.08] bg-white px-3.5 py-2 text-xs text-neutral-600 shadow-[0_1px_2px_rgba(0,0,0,0.02)] transition hover:border-blue-300 hover:text-neutral-900"
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((item) => {
              if (item.role === "notice") {
                return (
                  <div key={item.id} className="flex justify-center">
                    <div
                      className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs ${
                        item.noticeKind === "error"
                          ? "bg-red-50 text-red-700 ring-1 ring-red-200"
                          : "bg-neutral-200/70 text-neutral-600"
                      }`}
                    >
                      {item.noticeKind === "retry" ? (
                        <RefreshCw className="h-3 w-3" />
                      ) : item.noticeKind === "error" ? (
                        <AlertCircle className="h-3 w-3" />
                      ) : (
                        <Terminal className="h-3 w-3" />
                      )}
                      <span>{item.content}</span>
                    </div>
                  </div>
                );
              }

              if (item.role === "user") {
                return (
                  <div key={item.id} className="flex justify-end">
                    <div className="max-w-[82%] rounded-2xl bg-[#1f2328] px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap text-white shadow-sm">
                      {item.content}
                    </div>
                  </div>
                );
              }

              return (
                <div key={item.id} className="space-y-2">
                  {item.toolCalls && item.toolCalls.length > 0 && (
                    <div className="space-y-1">
                      {item.toolCalls.map((tool) => (
                        <ToolCard key={tool.id} tool={tool} />
                      ))}
                    </div>
                  )}
                  {item.content && (
                    <div className="prose-chat rounded-2xl border border-black/[0.06] bg-white px-4 py-3 text-sm text-neutral-800 shadow-[0_1px_2px_rgba(0,0,0,0.02)]">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>
                        {item.content}
                      </ReactMarkdown>
                    </div>
                  )}
                </div>
              );
            })
          )}

          {isStreaming && (
            <div className="flex items-center gap-2 text-xs text-neutral-400">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-500" />
              <span>Agent 正在思考与执行...</span>
            </div>
          )}
          <div ref={endRef} />
        </div>
      </div>

      {/* Floating rounded composer */}
      <div className="shrink-0 px-6 pb-5 pt-2">
        <div className="mx-auto max-w-3xl rounded-2xl border border-black/[0.1] bg-white p-2 shadow-[0_4px_20px_rgba(0,0,0,0.04)] transition focus-within:border-blue-400 focus-within:ring-2 focus-within:ring-blue-100">
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSubmit();
              }
            }}
            rows={2}
            placeholder={
              workspace
                ? "输入你的开发任务… (Enter 发送，Shift + Enter 换行)"
                : "请先选择一个项目文件夹…"
            }
            disabled={isStreaming || !workspace}
            className="w-full resize-none border-0 bg-transparent px-2.5 py-1.5 text-sm text-neutral-900 placeholder:text-neutral-400 focus:outline-none disabled:opacity-60"
          />
          <div className="flex items-center justify-between px-2 pt-1">
            <span className="text-[11px] text-neutral-400">
              {workspace
                ? `自动保存会话 · ${memoryEnabled ? "跨会话记忆已启用" : "跨会话记忆已关闭"}`
                : "未选择项目"}
            </span>
            <button
              type="button"
              onClick={handleSubmit}
              disabled={isStreaming || !workspace || !draft.trim()}
              className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#1f2328] text-white transition hover:bg-neutral-700 disabled:bg-neutral-200 disabled:text-neutral-400"
            >
              <ArrowUp className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>
    </main>
  );
};
