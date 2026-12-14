import React from "react";
import { FolderOpen, FolderPlus, MessageSquare, Plus, Trash2 } from "lucide-react";
import type { SessionMeta } from "../types";

interface SidebarProps {
  projects: string[];
  activeWorkspace: string;
  sessions: SessionMeta[];
  activeSessionId: string;
  isBusy: boolean;
  onPickFolder: () => void;
  onSelectProject: (workspace: string) => void;
  onRemoveProject: (workspace: string) => void;
  onNewSession: () => void;
  onSelectSession: (sessionId: string) => void;
}

function folderName(fullPath: string): string {
  const normalized = fullPath.replace(/\\/g, "/").replace(/\/+$/, "");
  const parts = normalized.split("/");
  return parts[parts.length - 1] || fullPath;
}

function formatShortTime(iso: string): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const diffMs = Date.now() - date.getTime();
  const diffMin = Math.floor(diffMs / 60_000);
  if (diffMin < 1) return "刚刚";
  if (diffMin < 60) return `${diffMin}m`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h`;
  const diffDays = Math.floor(diffHr / 24);
  return `${diffDays}d`;
}

export const Sidebar: React.FC<SidebarProps> = ({
  projects,
  activeWorkspace,
  sessions,
  activeSessionId,
  isBusy,
  onPickFolder,
  onSelectProject,
  onRemoveProject,
  onNewSession,
  onSelectSession,
}) => {
  return (
    <aside className="flex h-full w-64 shrink-0 flex-col border-r border-black/[0.06] bg-[#f3f4f6]/80 select-none">
      {/* Top draggable area for macOS traffic lights */}
      <div className="titlebar-drag flex h-12 items-center justify-end px-3 pt-1">
        <button
          type="button"
          onClick={onPickFolder}
          disabled={isBusy}
          title="打开项目文件夹"
          className="titlebar-no-drag flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-neutral-600 transition hover:bg-black/[0.06] hover:text-neutral-900 disabled:opacity-40"
        >
          <FolderPlus className="h-3.5 w-3.5" />
          <span>打开项目</span>
        </button>
      </div>

      {/* Primary action: New Conversation */}
      <div className="px-3 pb-3">
        <button
          type="button"
          onClick={onNewSession}
          disabled={isBusy || !activeWorkspace}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-black/[0.08] bg-white px-3 py-2 text-sm font-medium text-neutral-800 shadow-[0_1px_2px_rgba(0,0,0,0.03)] transition hover:bg-neutral-50 active:scale-[0.99] disabled:opacity-50"
        >
          <Plus className="h-4 w-4 text-neutral-600" />
          <span>新建对话</span>
        </button>
      </div>

      {/* Projects & Sessions Tree */}
      <div className="flex-1 overflow-y-auto px-2 pb-4">
        <div className="px-2 pb-1.5 text-[11px] font-semibold tracking-wider text-neutral-400 uppercase">
          项目与会话
        </div>

        <div className="space-y-2">
          {projects.length === 0 ? (
            <div className="rounded-xl border border-dashed border-black/[0.1] px-3 py-5 text-center text-xs text-neutral-400">
              尚未打开项目
              <div className="mt-1 text-[11px]">点击右上角「打开项目」选择文件夹</div>
            </div>
          ) : (
            projects.map((projectPath) => {
              const isActiveProject = projectPath === activeWorkspace;
              return (
                <div key={projectPath} className="space-y-0.5">
                  <div
                    className={`group flex items-center justify-between rounded-lg px-2 py-1.5 text-sm transition ${
                      isActiveProject
                        ? "bg-black/[0.06] font-medium text-neutral-900"
                        : "text-neutral-600 hover:bg-black/[0.04] hover:text-neutral-900"
                    }`}
                  >
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => onSelectProject(projectPath)}
                      className="flex min-w-0 flex-1 items-center gap-2 text-left"
                      title={projectPath}
                    >
                      <FolderOpen
                        className={`h-4 w-4 shrink-0 ${
                          isActiveProject ? "text-blue-600" : "text-neutral-400"
                        }`}
                      />
                      <span className="truncate">{folderName(projectPath)}</span>
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onRemoveProject(projectPath);
                      }}
                      title="从列表移除"
                      className="hidden rounded p-1 text-neutral-400 hover:bg-black/[0.06] hover:text-red-500 group-hover:block"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>

                  {/* Sessions under the active project */}
                  {isActiveProject && (
                    <div className="ml-3 space-y-0.5 border-l border-black/[0.07] pl-2 pt-0.5">
                      {sessions.length === 0 ? (
                        <div className="px-2 py-1 text-xs text-neutral-400">暂无历史会话</div>
                      ) : (
                        sessions.map((session) => {
                          const isSelected = session.session_id === activeSessionId;
                          return (
                            <button
                              key={session.session_id}
                              type="button"
                              disabled={isBusy}
                              onClick={() => onSelectSession(session.session_id)}
                              className={`flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left text-[13px] transition ${
                                isSelected
                                  ? "bg-white font-medium text-neutral-900 shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
                                  : "text-neutral-600 hover:bg-black/[0.04] hover:text-neutral-900"
                              }`}
                            >
                              <span className="flex min-w-0 items-center gap-1.5">
                                <MessageSquare className="h-3.5 w-3.5 shrink-0 text-neutral-400" />
                                <span className="truncate font-mono text-xs">
                                  {session.session_id.slice(0, 8)}
                                </span>
                              </span>
                              <span className="ml-2 shrink-0 text-[11px] text-neutral-400">
                                {formatShortTime(session.updated_at)}
                              </span>
                            </button>
                          );
                        })
                      )}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Footer status */}
      <div className="border-t border-black/[0.06] px-3 py-2.5 text-[11px] text-neutral-500">
        <div className="truncate font-medium text-neutral-700">KoiAgent</div>
        <div className="truncate text-neutral-400">stdio JSON-RPC 2.0</div>
      </div>
    </aside>
  );
};
