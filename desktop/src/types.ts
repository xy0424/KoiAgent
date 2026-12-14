export interface SessionMeta {
  session_id: string;
  workspace: string;
  created_at: string;
  updated_at: string;
  message_count?: number;
  has_summary?: boolean;
}

export interface ToolCallItem {
  id: string;
  name: string;
  arguments: Record<string, unknown>;
  result?: string;
  isError?: boolean;
  status: "running" | "done" | "error";
}

export interface ChatTurnItem {
  id: string;
  role: "user" | "assistant" | "notice";
  content: string;
  toolCalls?: ToolCallItem[];
  noticeKind?: "compacted" | "retry" | "error";
}

export interface MemoryItemMeta {
  filename: string;
  name: string;
  description: string;
  type: string;
  age_label: string;
  freshness_notice: string;
}

export interface MemoryListResponse {
  enabled: boolean;
  memory_dir: string | null;
  entrypoint: string;
  items: MemoryItemMeta[];
}

export interface MemoryReadResponse {
  filename: string;
  content: string;
  age_label: string;
  freshness_notice: string;
}

export interface AgentEventMetadata {
  tool_call_id?: string;
  tool_name?: string;
  arguments?: Record<string, unknown>;
  is_error?: boolean;
  model?: string;
  tokens_before?: number;
  tokens_after?: number;
  [key: string]: unknown;
}

/** Mirrors koi_agent.agent.events.AgentEvent, which puts tool data in `metadata`. */
export interface AgentEventPayload {
  type:
    | "text_delta"
    | "tool_call_started"
    | "tool_call_completed"
    | "context_compacted"
    | "retry"
    | "turn_completed"
    | "error";
  text?: string;
  metadata?: AgentEventMetadata;
}

export interface StoredMessage {
  role: "user" | "assistant" | "tool";
  content: string;
  tool_calls?: Array<{
    id: string;
    name: string;
    arguments: Record<string, unknown>;
  }>;
  tool_call_id?: string | null;
}

declare global {
  interface Window {
    codeAgent: {
      listProjects: () => Promise<string[]>;
      pickFolder: () => Promise<{ chosen: string; projects: string[] } | null>;
      removeProject: (targetPath: string) => Promise<string[]>;
      rpc: <T = Record<string, unknown>>(
        method: string,
        params?: Record<string, unknown>
      ) => Promise<T>;
      onEvent: (cb: (payload: AgentEventPayload) => void) => () => void;
      onStderr: (cb: (text: string) => void) => () => void;
    };
  }
}
