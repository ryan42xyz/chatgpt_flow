# ChatGPT Flow

[English](#english) | [中文](#中文)

---

<a name="english"></a>

A Chrome extension that captures ChatGPT conversations, exports them as Markdown, and distills core insights via a local LLM.

## Features

- **Conversation Capture** — Automatically captures messages from ChatGPT using DOM observation
- **Markdown Export** — Download any conversation as a clean `.md` file
- **Batch Export** — Download all saved conversations at once
- **Conversation Index** — Browse and manage captured conversations in the sidebar panel
- **Distillation** — Extract core insights, key decisions, mental model shifts, and open tensions from conversations via a local [OpenCode](https://opencode.ai) server (not a summary — a structured intellectual residue)

## Screenshots

| Extension Installed | Capture & Export |
|:---:|:---:|
| ![Extension installed in Chrome](docs/screenshots/01-extension-installed.png) | ![Side panel with conversation capture and Markdown download](docs/screenshots/02-capture-and-export.png) |

| Distill In Progress | Distill Results |
|:---:|:---:|
| ![Distillation running with live logs](docs/screenshots/03-distill-in-progress.png) | ![Distilled insights output](docs/screenshots/04-distill-results.png) |

## Installation

1. Clone or download this repository
2. Open Chrome and go to `chrome://extensions/`
3. Enable **Developer mode** (toggle in top-right)
4. Click **Load unpacked** and select the `extension/` directory
5. Navigate to [chatgpt.com](https://chatgpt.com)

## Usage

### Capture & Export

1. Open any ChatGPT conversation
2. Press `Cmd+Shift+S` (Mac) / `Ctrl+Shift+S` (Windows) to open the side panel
3. Click **Refresh** to capture the current conversation
4. Click **Download Markdown** to export

Click any conversation in the list to download it individually, or **Download All** for batch export.

### Distillation

The Distill feature connects directly to a local OpenCode server to extract structured insights from conversations.

1. Make sure OpenCode is running: `opencode serve --port 4096`
2. Open the **Distill** section in the panel
3. Configure the model (default: `openai/gpt-5.2`)
4. Click **Distill Conversation**

The live log shows each step in real time (session creation, message send, polling, reply). Once complete, the distilled `.md` file is auto-downloaded.

**Distillation output structure:**
- **Core Insights** — Fundamental truths and mental models
- **Key Decisions** — Choices made and their rationale
- **Mental Model Shifts** — Where understanding changed
- **Actionable Takeaways** — Concrete next steps and patterns
- **Open Tensions** — Unresolved trade-offs
- **Artifacts** — Code, configs, URLs worth preserving

## Project Structure

```
chatgpt_flow/
├── extension/            # Chrome extension (core)
│   ├── manifest.json     # Extension config (Manifest V3)
│   ├── content.js        # DOM capture & message extraction
│   ├── panel.html        # Side panel UI
│   ├── panel.js          # Panel logic, download & distillation
│   ├── markdown.js       # Markdown conversion module
│   ├── background.js     # Keyboard shortcuts & icon click
│   └── styles.css        # Panel styling
├── server/               # Optional: legacy extraction server
│   ├── server.py         # HTTP API (port 17777)
│   ├── openai_proxy.py   # OpenCode-to-OpenAI bridge (kept for reference)
│   ├── storage.py        # SQLite append-only storage
│   └── llm/              # Ollama wrapper scripts
├── docs/                 # Design documents & screenshots
└── README.md
```

## Architecture

```
ChatGPT webpage (chatgpt.com)
    │
    │  DOM observation (MutationObserver)
    ▼
Chrome Extension (content.js)
    │
    │  chrome.storage.local
    ▼
Side Panel (panel.js)
    │
    ├── Download Markdown ──► .md file
    │
    └── Distill ──► OpenCode server (localhost:4096)
                        │
                        │  session create → send message → poll → cleanup
                        ▼
                    Distilled .md file (auto-download)
```

The extension talks to OpenCode directly — no proxy or bridge needed. OpenCode handles model routing (OpenAI, Anthropic, etc.) through its provider system.

## Development Notes

- Chrome Manifest V3 with `chrome.storage.local` for persistence
- Conversation data stored under `raw_turns_{conversation_id}` keys
- Conversation list stored under `conversation_index` key
- OpenCode auth: Basic Auth with credentials configured in `panel.js`
- DOM selectors may need updates if ChatGPT changes its UI structure

## License

MIT

---

<a name="中文"></a>

# ChatGPT Flow（中文）

一个 Chrome 扩展，用于捕获 ChatGPT 对话内容、导出为 Markdown 文件，并通过本地 LLM 提炼核心洞见。

## 功能特性

- **对话捕获** — 通过 DOM 观测自动捕获 ChatGPT 消息
- **Markdown 导出** — 将任意对话下载为干净的 `.md` 文件
- **批量导出** — 一键下载所有已保存的对话
- **对话索引** — 在侧边栏面板中浏览和管理已捕获的对话
- **内容蒸馏** — 通过本地 [OpenCode](https://opencode.ai) 服务器从对话中提取核心洞见、关键决策、思维模型转变和悬而未决的张力（不是摘要，而是结构化的知识沉淀）

## 安装方法

1. 克隆或下载本仓库
2. 打开 Chrome，访问 `chrome://extensions/`
3. 开启右上角的**开发者模式**
4. 点击**加载已解压的扩展程序**，选择 `extension/` 目录
5. 访问 [chatgpt.com](https://chatgpt.com)

## 使用方法

### 捕获与导出

1. 打开任意 ChatGPT 对话
2. 按 `Cmd+Shift+S`（Mac）/ `Ctrl+Shift+S`（Windows）打开侧边栏
3. 点击 **Refresh** 捕获当前对话
4. 点击 **Download Markdown** 导出

点击列表中任意对话可单独下载，或点击 **Download All** 批量导出。

### 内容蒸馏

蒸馏功能直接连接本地 OpenCode 服务器，从对话中提取结构化洞见。

1. 确保 OpenCode 正在运行：`opencode serve --port 4096`
2. 在面板中打开 **Distill** 区域
3. 配置模型（默认：`openai/gpt-5.2`）
4. 点击 **Distill Conversation**

实时日志会显示每个步骤（创建会话、发送消息、轮询、获取回复）。完成后，蒸馏结果 `.md` 文件将自动下载。

**蒸馏输出结构：**
- **核心洞见** — 基本真理与思维模型
- **关键决策** — 所做的选择及其理由
- **思维模型转变** — 理解发生变化的节点
- **可执行要点** — 具体的后续步骤和可复用模式
- **悬而未决的张力** — 尚未解决的权衡
- **产出物** — 值得保留的代码、配置、URL 等

## 项目结构

```
chatgpt_flow/
├── extension/            # Chrome 扩展（核心）
│   ├── manifest.json     # 扩展配置（Manifest V3）
│   ├── content.js        # DOM 捕获与消息提取
│   ├── panel.html        # 侧边栏界面
│   ├── panel.js          # 面板逻辑、下载与蒸馏
│   ├── markdown.js       # Markdown 转换模块
│   ├── background.js     # 键盘快捷键与图标点击
│   └── styles.css        # 面板样式
├── server/               # 可选：历史版提取服务
│   ├── server.py         # HTTP API（端口 17777）
│   ├── openai_proxy.py   # OpenCode 转 OpenAI 桥接（保留参考）
│   ├── storage.py        # SQLite append-only 存储
│   └── llm/              # Ollama 包装脚本
├── docs/                 # 设计文档与截图
└── README.md
```

## 架构说明

```
ChatGPT 网页（chatgpt.com）
    │
    │  DOM 观测（MutationObserver）
    ▼
Chrome 扩展（content.js）
    │
    │  chrome.storage.local
    ▼
侧边栏面板（panel.js）
    │
    ├── 下载 Markdown ──► .md 文件
    │
    └── 蒸馏 ──► OpenCode 服务器（localhost:4096）
                        │
                        │  创建会话 → 发送消息 → 轮询 → 清理
                        ▼
                    蒸馏结果 .md 文件（自动下载）
```

扩展直接与 OpenCode 通信，无需代理或桥接层。OpenCode 通过其提供商系统处理模型路由（OpenAI、Anthropic 等）。

## 开发说明

- 使用 Chrome Manifest V3，通过 `chrome.storage.local` 持久化数据
- 对话数据存储在 `raw_turns_{conversation_id}` 键下
- 对话列表存储在 `conversation_index` 键下
- OpenCode 认证：Basic Auth，凭据配置在 `panel.js` 中
- 若 ChatGPT 更新 UI 结构，DOM 选择器可能需要相应调整

## 许可证

MIT
