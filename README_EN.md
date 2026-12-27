# KoiAgent

<p align="center">
  <b>A lightweight, independently built cross-platform AI Coding Agent</b>
</p>

<p align="center">
  <a href="README.md">简体中文</a> · <b>English</b>
</p>

<p align="center">
  <img src="docs/images/demo.png" alt="KoiAgent Desktop UI" width="900" />
</p>

---

### Overview

**KoiAgent** is a lightweight, independently built AI coding agent featuring a clean Python backend (~3,500 SLOC) and a cross-platform **Electron + React + Tailwind CSS** desktop client communicating over **stdio JSON-RPC 2.0** (compatible with **macOS, Windows, and Linux**).

### Motivation

I started building KoiAgent neither to simply clone an existing coding agent nor to pile on more features.

While exploring [Claude Code](https://github.com/anthropics/claude-code), [Pi Agent](https://github.com/badlogic/pi-mono), and various Python agent frameworks, I noticed that many critical mechanisms are hidden inside complex abstractions or massive codebases. How a model decides to invoke tools, how tool results enter the context, when context gets compacted, and how sessions are persisted and restored—these questions are difficult to truly understand just by using a framework.

With learning and hands-on practice as the goal, I set out to build my own coding agent from the ground up. The project draws on proven ideas from Claude Code and Pi Agent, while reorganizing the code and making engineering trade-offs based on my own understanding. Through this process, I want to verify whether a coding agent's core execution pipeline can be cleanly implemented without heavy frameworks, tested step by step, and ultimately put to use in real-world programming.

KoiAgent is also an ongoing engineering experiment. Through real-world usage and benchmark testing, we continuously uncover issues, validate solutions, and refine the implementation—gradually shaping a clean and reliable coding agent architecture.

### Key Features

- **Unified Streaming LLM Layer**: Supports OpenAI, DeepSeek, and Anthropic streaming & tool calls, plus an optional lightweight model for memory tasks.
- **Resilient ReAct Loop**: Pre-request tool-pair repair, reactive compaction on overflow, exponential backoff retries, and output truncation recovery.
- **7 Coding Tools & Concurrency**: Built-in `read`, `write`, `edit`, `bash`, `grep`, `find`, and `ls` with concurrent read-only batching and automatic disk persistence for large outputs.
- **Context Compaction & Sessions**: Usage-anchored context summarization and atomic project-scoped JSONL session persistence.
- **Cross-Session Long-Term Memory**: Two-tier `MEMORY.md` index + topic files with per-turn Top-5 recall, session deduplication, and silent background extraction.
- **Cross-Platform Desktop Client**: Three-pane Electron + React workspace with project picker, session switching, collapsible tool cards, and a live memory toggle.

### Project Structure

```text
KoiAgent/
├── src/koi_agent/           # Python backend core
│   ├── agent/               # ReAct loop, error recovery, prompts, CodingAgent facade
│   ├── context/             # Token estimation & structured compaction
│   ├── llm/                 # Multi-provider streaming client & config loader
│   ├── memory/              # Cross-session memory (index, scan, Top-5 recall, background extract)
│   ├── rpc/                 # stdio JSON-RPC 2.0 server
│   ├── session/             # Atomic JSONL persistence & recovery
│   └── tools/               # 7 coding tools, read-only batch concurrency, output persistence
├── desktop/                 # Electron + React + Tailwind CSS desktop client
│   ├── electron/            # Node.js main process (child process, stdio RPC bridge, native picker)
│   └── src/                 # Three-pane React workspace UI
├── config/
│   └── agent.toml.example   # Configuration template
└── pyproject.toml           # Python dependencies & build configuration
```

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

- [x] **Benchmark Evaluation**: Integrate with Harbor to run the full 89-task Terminal-Bench 2.0 baseline (**73 / 89, 82.02%** — see raw sanitized results in [REPORT.md](eval/results/REPORT.md) and the 3-way comparison report in [COMPARISON_REPORT.md](eval/results/COMPARISON_REPORT.md); note: the comparison report is AI-summarized from verified evaluation logs).
- [ ] **Evaluation-Driven Tuning**: Analyze evaluation trajectories and failures to iteratively improve prompts, tool handling, and context management.
- [ ] **Extensibility (Hooks / Skills / MCP)**: Add lifecycle hooks, progressive `SKILL.md` loading, and Model Context Protocol (MCP) tool support.
- [ ] **Subagents & Self-Improving Memory**: Add lightweight subagent delegation, periodic memory consolidation, and automatic skill distillation.
- [ ] **Interaction & Session Enhancements**: Support mid-turn interruption (Interrupt) and steering/follow-up messages, session branching/rewind (`/fork` / `/rewind`), and auto-generated session titles.
- [ ] **Permission Gate**: Add tiered approval controls for `bash` and file edits, with interactive confirmation cards in the desktop client.

### Acknowledgements

Architectural design and engineering practices were informed by [Claude Code](https://github.com/anthropics/claude-code), [Pi Agent](https://github.com/badlogic/pi-mono), [my-pi-agent](https://github.com/zxj-2023/my-pi-agent), and other open-source engineering projects.
