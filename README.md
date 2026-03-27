# ChatGPT Flow

A Chrome extension that captures ChatGPT conversations, exports them as Markdown, and distills core insights via a local LLM.

## Features

- **Conversation Capture** -- Automatically captures messages from ChatGPT using DOM observation
- **Markdown Export** -- Download any conversation as a clean `.md` file
- **Batch Export** -- Download all saved conversations at once
- **Conversation Index** -- Browse and manage captured conversations in the sidebar panel
- **Distillation** -- Extract core insights, key decisions, mental model shifts, and open tensions from conversations via a local [OpenCode](https://opencode.ai) server (not a summary -- a structured intellectual residue)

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
- **Core Insights** -- Fundamental truths and mental models
- **Key Decisions** -- Choices made and their rationale
- **Mental Model Shifts** -- Where understanding changed
- **Actionable Takeaways** -- Concrete next steps and patterns
- **Open Tensions** -- Unresolved trade-offs
- **Artifacts** -- Code, configs, URLs worth preserving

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
│   ├── openai_proxy.py   # OpenCode-to-OpenAI bridge (unused, kept for reference)
│   ├── storage.py        # SQLite append-only storage
│   └── llm/              # Ollama wrapper scripts
├── docs/                 # Design documents
│   └── screenshots/      # Extension screenshots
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

The extension talks to OpenCode directly -- no proxy or bridge needed. OpenCode handles model routing (OpenAI, Anthropic, etc.) through its provider system.

## Development

- Chrome Manifest V3 with `chrome.storage.local` for persistence
- Conversation data: `raw_turns_{conversation_id}` keys
- Conversation list: `conversation_index` key
- OpenCode auth: Basic Auth with credentials in `panel.js`
- DOM selectors may need updates if ChatGPT changes its UI structure

## License

MIT
