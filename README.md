# KoiAgent

<p align="center">
  <b>轻量、独立实现的跨平台 AI 编码智能体</b>
</p>

<p align="center">
  <b>简体中文</b> · <a href="README_EN.md">English</a>
</p>

<p align="center">
  <img src="docs/images/demo.png" alt="KoiAgent Desktop UI" width="900" />
</p>

---

### 项目简介

**KoiAgent** 是一个从零构建的轻量级编码智能体系统，后端采用纯 Python 实现（~3,500 行核心代码），前端采用与 OpenAI Codex 桌面端同构的 **Electron + React + Tailwind CSS** 三栏工作台，通过 **stdio JSON-RPC 2.0** 协议与 Python 后端解耦通信，支持 **macOS / Windows / Linux**。

### 设计初衷

我开始做 KoiAgent，并不是为了简单复刻某个现成的 Coding Agent，也不是为了堆积更多功能。

在接触 [Claude Code](https://github.com/anthropics/claude-code)、[Pi Agent](https://github.com/badlogic/pi-mono) 以及各种 Python Agent 框架的过程中，我发现很多关键机制通常被隐藏在复杂的框架或庞大的工程结构中。模型是如何决定调用工具的，工具结果如何进入上下文，上下文什么时候压缩，会话如何保存和恢复，这些问题很难通过直接使用框架真正理解。

因此，我希望以学习和实践为目的，从底层亲自实现一个属于自己的 Coding Agent。这个项目会参考 Claude Code 和 Pi Agent 中经过验证的设计，但会根据自己的理解重新组织代码和做出取舍。通过这个过程，我想验证一个 Coding Agent 的核心运行链路能否在不依赖重型框架的情况下被清晰实现、逐步测试，并最终用于真实的编程工作。

KoiAgent 也是一个持续演进的工程实验。我们会在实际使用和测试中不断发现问题、验证方案并改进实现，逐步形成一套清晰、可靠的 Coding Agent 架构。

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
├── src/koi_agent/           # Python 后端核心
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

#### 1. 安装 Python 后端依赖（推荐 Python 3.12+）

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

- [x] **权威基准评测**：接入 Harbor 框架，完成 Terminal-Bench 2.0（89 题）全量基线测评（**73 / 89，82.02%**，原始脱敏结果见 [REPORT.md](eval/results/REPORT.md)，三方对比报告见 [COMPARISON_REPORT.md](eval/results/COMPARISON_REPORT.md)，注：该对比报告基于实测日志由 AI 总结生成）。
- [ ] **基于评测结果调优**：结合评测轨迹与失败案例，针对性优化提示词、工具策略与上下文管理。
- [ ] **可扩展体系（Hooks / Skills / MCP）**：引入生命周期钩子（Hooks）、自定义 `SKILL.md` 渐进式加载与 MCP 工具协议接入。
- [ ] **子智能体与记忆自进化**：引入轻量 Subagent 委派、定期记忆整理与可复用工作流自动沉淀。
- [ ] **交互体验与会话增强**：支持运行中打断回答（Interrupt）与追加指令（Steer / Follow-up）、会话分支与回溯（`/fork` / `/rewind`）以及会话自动标题。
- [ ] **权限审批门禁（PermissionGate）**：为 `bash` 与文件修改接入分级安全审批，高危操作在桌面端弹审批卡片确认。

### 致谢

架构设计与工程实践参考了 [Claude Code](https://github.com/anthropics/claude-code)、[Pi Agent](https://github.com/badlogic/pi-mono)、[my-pi-agent](https://github.com/zxj-2023/my-pi-agent) 等优秀开源与工程项目。
