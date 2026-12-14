# KoiAgent

<p align="center">
  <b>轻量、独立实现的跨平台 AI 编码智能体</b><br/>
  A lightweight, independently built cross-platform AI Coding Agent
</p>

<p align="center">
  <a href="#简体中文">简体中文</a> · <a href="#english">English</a>
</p>

<p align="center">
  <img src="docs/images/demo.png" alt="KoiAgent Desktop UI" width="900" />
</p>

---

## 简体中文

### 项目简介

**KoiAgent** 是一个从零构建的轻量级编码智能体系统，后端采用纯 Python 实现（~3,500 行核心代码），前端采用与 OpenAI Codex 桌面端同构的 **Electron + React + Tailwind CSS** 三栏工作台，通过 **stdio JSON-RPC 2.0** 协议与 Python 后端解耦通信，支持 **macOS / Windows / Linux**。

### 设计初衷

目前主流的开源 Coding Agent 大多来自 TypeScript 生态，纯 Python 实现相对偏少；而选择 Python 的项目大多直接套用 LangChain / LangGraph 等重型编排框架——框架成了黑盒，底层的上下文管理、工具调度与容错取舍往往来不及亲自验证。

为了深入学习 [Claude Code](https://github.com/anthropics/claude-code)、[Pi Agent](https://github.com/badlogic/pi-mono) 等经典 Agent Harness 的设计思想，我与 AI 结对从零独立实现了 **KoiAgent**：不依赖任何重型 Agent 框架，亲手将 ReAct 循环、上下文压缩、工具并发、异常自愈与跨会话长期记忆逐一实现并验证。

### 核心特性

- **多模型统一流式层**：支持 OpenAI / DeepSeek / Anthropic 流式输出与工具调用，并支持为长期记忆单独配置轻量模型。
- **稳健的 ReAct 循环**：内置工具调用配对自愈、上下文超限被动强压、指数退避重试以及输出截断自动恢复。
- **7 大编码工具与并发调度**：内置 `read` / `write` / `edit` / `bash` / `grep` / `find` / `ls`，相邻只读工具自动并发、大输出自动落盘按需回读。
- **上下文压缩与会话持久化**：基于真实 Token 用量自动摘要压缩，按项目归档原子保存 JSONL 历史会话。
- **跨会话长期记忆**：采用 `MEMORY.md` 索引 + 独立主题文件两级结构，支持每轮 Top 5 主动预取、会话去重与后台静默提取。
- **跨平台桌面客户端**：基于 Electron + React 的三栏工作台，支持选项目文件夹、会话切换、工具折叠卡片与长期记忆实时开关。

### 目录结构

```text
KoiAgent/
├── src/koi_agent/       # Python 后端核心
│   ├── agent/               # ReAct 主循环、异常恢复、提示词、CodingAgent 门面
│   ├── context/             # Token 估算与结构化摘要压缩
│   ├── llm/                 # 多模型统一流式客户端与配置加载
│   ├── memory/              # 跨会话长期记忆（索引、扫描、Top 5 预取、后台提取）
│   ├── rpc/                 # stdio JSON-RPC 2.0 服务端
│   ├── session/             # JSONL 原子持久化与中断恢复
│   └── tools/               # 7 大编码工具、并发调度、大输出落盘
├── desktop/                 # Electron + React + Tailwind CSS 桌面客户端
│   ├── electron/            # Node.js 主进程（子进程管理、stdio RPC 桥、原生选目录）
│   └── src/                 # React 三栏工作台界面
├── config/
│   └── agent.toml.example   # 配置文件模版
└── pyproject.toml           # Python 项目依赖与构建配置
```

### 快速开始

#### 1. 安装 Python 后端依赖（推荐 Python 3.11+）

```bash
pip install -e ".[all-providers]"
```

#### 2. 配置 API Key

复制示例配置并填入你的模型 Key：

```bash
cp config/agent.toml.example config/agent.toml
```

编辑 `config/agent.toml`：

```toml
[llm]
provider = "deepseek"          # 支持 deepseek / openai / anthropic
model = "deepseek-flash"
base_url = "https://api.deepseek.com"
api_key = "your-api-key"

# 可选：为长期记忆检索与后台提取指定更便宜/更快的模型
# [memory_llm]
# model = "deepseek-flash"
```

#### 3. 启动桌面客户端（推荐 Node.js 20+）

```bash
cd desktop
npm install
npm start
```

### 未来计划

- [ ] **权威基准评测**：接入 Harbor 框架，完成 Terminal-Bench 2.0（89 题）全量基线测评。
- [ ] **基于评测结果调优**：结合评测轨迹与失败案例，针对性优化提示词、工具策略与上下文管理。
- [ ] **可扩展体系（Hooks / Skills / MCP）**：引入生命周期钩子（Hooks）、自定义 `SKILL.md` 渐进式加载与 MCP 工具协议接入。
- [ ] **子智能体与记忆自进化**：引入轻量 Subagent 委派、定期记忆整理与可复用工作流自动沉淀。
- [ ] **交互体验与会话增强**：支持运行中打断回答（Interrupt）与追加指令（Steer / Follow-up）、会话分支与回溯（`/fork` / `/rewind`）以及会话自动标题。
- [ ] **权限审批门禁（PermissionGate）**：为 `bash` 与文件修改接入分级安全审批，高危操作在桌面端弹审批卡片确认。

### 致谢

架构设计与工程实践参考了 [Claude Code](https://github.com/anthropics/claude-code)、[Pi Agent](https://github.com/badlogic/pi-mono) 等优秀开源与工程项目。

---

## English

### Overview

**KoiAgent** is a lightweight, independently built AI coding agent featuring a clean Python backend (~3,500 SLOC) and a cross-platform **Electron + React + Tailwind CSS** desktop client communicating over **stdio JSON-RPC 2.0** (compatible with **macOS, Windows, and Linux**).

### Motivation

Most popular open-source coding agents come from the TypeScript ecosystem, while pure-Python implementations are relatively rare—and many Python projects wrap heavy orchestration frameworks like LangChain or LangGraph, turning the runtime into a black box where core principles and engineering trade-offs are hard to verify firsthand.

To deeply study the harness design behind classic agents like [Claude Code](https://github.com/anthropics/claude-code) and [Pi Agent](https://github.com/badlogic/pi-mono), I built **KoiAgent** from scratch together with AI—free of heavy agent frameworks—implementing and verifying the ReAct loop, context compaction, tool concurrency, error recovery, and cross-session memory firsthand.

### Key Features

- **Unified Streaming LLM Layer**: Supports OpenAI, DeepSeek, and Anthropic streaming & tool calls, plus an optional lightweight model for memory tasks.
- **Resilient ReAct Loop**: Pre-request tool-pair repair, reactive compaction on overflow, exponential backoff retries, and output truncation recovery.
- **7 Coding Tools & Concurrency**: Built-in `read`, `write`, `edit`, `bash`, `grep`, `find`, and `ls` with concurrent read-only batching and automatic disk persistence for large outputs.
- **Context Compaction & Sessions**: Usage-anchored context summarization and atomic project-scoped JSONL session persistence.
- **Cross-Session Long-Term Memory**: Two-tier `MEMORY.md` index + topic files with per-turn Top-5 recall, session deduplication, and silent background extraction.
- **Cross-Platform Desktop Client**: Three-pane Electron + React workspace with project picker, session switching, collapsible tool cards, and a live memory toggle.

### Quick Start

```bash
# 1. Install the Python package (Python 3.12+ recommended)
pip install -e ".[all-providers]"

# 2. Configure your API key
cp config/agent.toml.example config/agent.toml
# Edit config/agent.toml and set your api_key

# 3. Launch the Electron desktop client (Node.js 20+ recommended)
cd desktop
npm install
npm start
```

### Roadmap

- [ ] **Benchmark Evaluation**: Integrate with Harbor to run the full 89-task Terminal-Bench 2.0 baseline.
- [ ] **Evaluation-Driven Tuning**: Analyze evaluation trajectories and failures to iteratively improve prompts, tool handling, and context management.
- [ ] **Extensibility (Hooks / Skills / MCP)**: Add lifecycle hooks, progressive `SKILL.md` loading, and Model Context Protocol (MCP) tool support.
- [ ] **Subagents & Self-Improving Memory**: Add lightweight subagent delegation, periodic memory consolidation, and automatic skill distillation.
- [ ] **Interaction & Session Enhancements**: Support mid-turn interruption (Interrupt) and steering/follow-up messages, session branching/rewind (`/fork` / `/rewind`), and auto-generated session titles.
- [ ] **Permission Gate**: Add tiered approval controls for `bash` and file edits, with interactive confirmation cards in the desktop client.

### Acknowledgements

Architectural design and engineering practices were informed by [Claude Code](https://github.com/anthropics/claude-code), [Pi Agent](https://github.com/badlogic/pi-mono), and other open-source engineering projects.
