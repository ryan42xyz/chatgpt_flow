# Agent Guide (chatgpt_flow)

Chrome extension that captures ChatGPT conversations and exports them as Markdown.

## Component Map

- `extension/`: Chrome extension (Manifest V3) -- the core product
  - `content.js`: DOM observation, message extraction, conversation index
  - `panel.html` / `panel.js`: UI with download + conversation list
  - `markdown.js`: Markdown conversion module
  - `background.js`: Keyboard shortcut + icon click handler
- `server/`: Optional local HTTP server for LLM extraction
  - `server.py`: API server (port 17777)
  - `storage.py`: Append-only SQLite storage
  - `*_client.py`: Model provider adapters (Codex / Ollama)
- `server/llm/`: Ollama CLI wrapper (`run_llm`)
- `docs/`: Design documents and requirements

## Chrome Extension Dev Loop

1. Load unpacked from `extension/` in `chrome://extensions/`
2. Navigate to chatgpt.com
3. Open panel with Cmd+Shift+S or click extension icon
4. Test capture + Markdown download

DOM selectors may break when ChatGPT UI changes. The selector strategy in `content.js` uses a fallback chain -- update the primary selectors first.

## Server (optional)

```bash
cd server
pip3 install -r requirements.txt
python3 server.py --port 17777
```

## Data

- Extension storage: `chrome.storage.local` keys `raw_turns_{id}` and `conversation_index`
- Server DB: `~/.llm_sidecar/agent_runtime.db` (local, do not commit)

## Safety

- Never commit API keys or tokens
- Storage is append-only by default
