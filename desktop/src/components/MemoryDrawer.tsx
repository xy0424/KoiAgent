import React, { useEffect, useState } from "react";
import { AlertTriangle, BookOpen, ChevronLeft, FileText, RefreshCw, X } from "lucide-react";
import type { MemoryListResponse, MemoryReadResponse } from "../types";

interface MemoryDrawerProps {
  open: boolean;
  data: MemoryListResponse;
  disabled: boolean;
  onClose: () => void;
  onRefresh: () => void;
  onToggleEnabled: (enabled: boolean) => void;
  onReadFile: (filename: string) => Promise<MemoryReadResponse>;
}

const TYPE_BADGE: Record<string, string> = {
  user: "bg-purple-50 text-purple-700 ring-purple-200",
  feedback: "bg-amber-50 text-amber-700 ring-amber-200",
  project: "bg-blue-50 text-blue-700 ring-blue-200",
};

export const MemoryDrawer: React.FC<MemoryDrawerProps> = ({
  open,
  data,
  disabled,
  onClose,
  onRefresh,
  onToggleEnabled,
  onReadFile,
}) => {
  const [selected, setSelected] = useState<MemoryReadResponse | null>(null);
  const [loadingFile, setLoadingFile] = useState(false);

  useEffect(() => {
    setSelected(null);
  }, [data.memory_dir]);

  if (!open) return null;

  const openFile = async (filename: string) => {
    setLoadingFile(true);
    try {
      const res = await onReadFile(filename);
      setSelected(res);
    } finally {
      setLoadingFile(false);
    }
  };

  return (
    <aside className="flex h-full w-80 shrink-0 flex-col border-l border-black/[0.06] bg-white">
      <div className="flex h-12 items-center justify-between border-b border-black/[0.06] px-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-neutral-800">
          {selected ? (
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              <span>返回列表</span>
            </button>
          ) : (
            <>
              <BookOpen className="h-4 w-4 text-blue-600" />
              <span>项目长期记忆</span>
            </>
          )}
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onRefresh}
            title="刷新记忆列表"
            className="rounded-lg p-1.5 text-neutral-400 transition hover:bg-neutral-100 hover:text-neutral-700"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-neutral-400 transition hover:bg-neutral-100 hover:text-neutral-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="border-b border-black/[0.06] bg-neutral-50/70 px-4 py-3">
        <div className="flex items-center justify-between gap-3">
          <div>
            <div className="text-xs font-medium text-neutral-800">启用长期记忆</div>
            <div className="mt-0.5 text-[11px] text-neutral-500">
              关闭后同时停用索引注入、Top 5 预取与后台提取
            </div>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={data.enabled}
            disabled={disabled}
            onClick={() => onToggleEnabled(!data.enabled)}
            className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors disabled:opacity-50 ${
              data.enabled ? "bg-blue-600" : "bg-neutral-300"
            }`}
          >
            <span
              className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
                data.enabled ? "translate-x-4.5" : "translate-x-0.5"
              }`}
            />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-4 text-xs">
        {!data.enabled ? (
          <div className="rounded-xl border border-dashed border-neutral-200 p-6 text-center text-neutral-500">
            长期记忆已关闭。本次对话不会注入历史记忆，也不会自动预取或后台提取新记忆。
          </div>
        ) : loadingFile ? (
          <div className="py-8 text-center text-neutral-400">正在加载记忆内容…</div>
        ) : selected ? (
          <div className="space-y-3">
            <div>
              <div className="font-mono text-sm font-semibold text-neutral-900">
                {selected.filename}
              </div>
              <div className="mt-0.5 text-[11px] text-neutral-400">
                更新于 {selected.age_label}
              </div>
            </div>
            {selected.freshness_notice && (
              <div className="flex items-start gap-2 rounded-xl bg-amber-50 p-2.5 text-[11px] text-amber-800 ring-1 ring-amber-200">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{selected.freshness_notice}</span>
              </div>
            )}
            <pre className="whitespace-pre-wrap rounded-xl bg-neutral-50 p-3 font-mono text-[11px] leading-relaxed text-neutral-800 ring-1 ring-black/[0.06]">
              {selected.content}
            </pre>
          </div>
        ) : (
          <div className="space-y-4">
            {data.memory_dir && (
              <div className="rounded-xl bg-neutral-50 p-2.5 font-mono text-[10px] break-all text-neutral-500 ring-1 ring-black/[0.05]">
                {data.memory_dir}
              </div>
            )}

            <div>
              <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-neutral-400">
                MEMORY.md 索引
              </div>
              {data.entrypoint ? (
                <pre className="max-h-40 overflow-auto whitespace-pre-wrap rounded-xl bg-neutral-50 p-2.5 font-mono text-[11px] text-neutral-700 ring-1 ring-black/[0.05]">
                  {data.entrypoint}
                </pre>
              ) : (
                <div className="rounded-xl border border-dashed border-neutral-200 p-3 text-center text-neutral-400">
                  暂无索引内容，对话后会自动沉淀
                </div>
              )}
            </div>

            <div>
              <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-neutral-400">
                二级记忆文件 ({data.items.length})
              </div>
              {data.items.length === 0 ? (
                <div className="rounded-xl border border-dashed border-neutral-200 p-4 text-center text-neutral-400">
                  还没有独立记忆文件
                </div>
              ) : (
                <div className="space-y-2">
                  {data.items.map((item) => (
                    <button
                      key={item.filename}
                      type="button"
                      onClick={() => openFile(item.filename)}
                      className="block w-full rounded-xl border border-black/[0.07] bg-white p-3 text-left transition hover:border-blue-300 hover:bg-blue-50/20"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex min-w-0 items-center gap-1.5 font-medium text-neutral-800">
                          <FileText className="h-3.5 w-3.5 shrink-0 text-neutral-400" />
                          <span className="truncate">{item.name}</span>
                        </span>
                        <span
                          className={`shrink-0 rounded-md px-1.5 py-0.5 text-[10px] font-medium ring-1 ${
                            TYPE_BADGE[item.type] ||
                            "bg-neutral-100 text-neutral-600 ring-neutral-200"
                          }`}
                        >
                          {item.type}
                        </span>
                      </div>
                      {item.description && (
                        <p className="mt-1 line-clamp-2 text-[11px] text-neutral-500">
                          {item.description}
                        </p>
                      )}
                      <div className="mt-1.5 flex items-center justify-between text-[10px] text-neutral-400">
                        <span className="truncate font-mono">{item.filename}</span>
                        <span className="shrink-0">{item.age_label}</span>
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </aside>
  );
};
