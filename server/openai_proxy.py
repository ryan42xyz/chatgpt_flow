#!/usr/bin/env python3
"""
OpenCode-to-OpenAI proxy server for ChatGPT Flow.

Bridges the Chrome extension (OpenAI-compatible API) to the local OpenCode server
(session-based API on localhost:4096).

Flow:
  Chrome ext -> POST localhost:8080/v1/chat/completions
    -> Creates OpenCode session
    -> Sends message via OpenCode API
    -> Polls for assistant reply
    -> Returns OpenAI-compatible response
    -> Deletes ephemeral session

Usage:
  python3 openai_proxy.py
  # Reads OPENCODE_BASE_URL and OPENCODE_PASSWORD from env or .env
"""

import json
import os
import sys
import time
import base64
import uuid
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

try:
    import requests
except ImportError:
    print("ERROR: 'requests' package required. Run: pip3 install requests")
    sys.exit(1)

# --- Load .env ---
def load_env():
    """Load env vars from .env files."""
    for env_path in [
        Path(__file__).parent / '.env',
        Path(__file__).parent.parent / '.env',
        Path('/Users/rshao/work/context-infrastructure/.env'),
    ]:
        if env_path.exists():
            for line in env_path.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, val = line.split('=', 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    if key and val and key not in os.environ:
                        os.environ[key] = val

load_env()

# --- Config ---
PORT = int(os.environ.get('PROXY_PORT', 8080))
OPENCODE_BASE_URL = os.environ.get('OPENCODE_BASE_URL', 'http://localhost:4096')
OPENCODE_USERNAME = os.environ.get('OPENCODE_USERNAME', 'opencode')
OPENCODE_PASSWORD = os.environ.get('OPENCODE_PASSWORD', '')

# Default model mapping: what the Chrome extension sends -> OpenCode model/provider
DEFAULT_MODEL = os.environ.get('DEFAULT_MODEL', 'gpt-4.1')
MODEL_MAP = {
    # model_name -> (opencode_model_id, opencode_provider_id)
    'gpt-5.4':   ('gpt-4.1', 'openai'),
    'gpt-4.1':   ('gpt-4.1', 'openai'),
    'gpt-4':     ('gpt-4.1', 'openai'),
    'gpt-4o':    ('gpt-4o', 'openai'),
    'claude-sonnet': ('claude-sonnet-4-6', 'anthropic'),
    'claude-opus':   ('claude-opus-4-6', 'anthropic'),
    'glm-5':     ('glm-5', 'zai-coding-plan'),
}


class OpenCodeBridge:
    """Bridge between OpenAI-compatible API and OpenCode session API."""

    def __init__(self):
        self.base_url = OPENCODE_BASE_URL
        if OPENCODE_PASSWORD:
            creds = f"{OPENCODE_USERNAME}:{OPENCODE_PASSWORD}"
            encoded = base64.b64encode(creds.encode()).decode()
            self.headers = {"Authorization": f"Basic {encoded}"}
        else:
            self.headers = {}

    def health_check(self):
        """Check if OpenCode server is reachable."""
        try:
            resp = requests.get(f"{self.base_url}/session", headers=self.headers, timeout=5)
            return resp.status_code == 200
        except Exception:
            return False

    def create_session(self, title):
        resp = requests.post(
            f"{self.base_url}/session",
            json={"title": title},
            headers=self.headers,
            timeout=10
        )
        resp.raise_for_status()
        return resp.json()['id']

    def send_message(self, session_id, text, model_id, provider_id):
        payload = {
            "parts": [{"type": "text", "text": text}],
            "model": {
                "modelID": model_id,
                "providerID": provider_id
            },
            "agent": "OpenCode-Builder"
        }
        resp = requests.post(
            f"{self.base_url}/session/{session_id}/message",
            json=payload,
            headers=self.headers,
            timeout=300  # 5 min for long distillations
        )
        resp.raise_for_status()
        return resp

    def get_messages(self, session_id):
        resp = requests.get(
            f"{self.base_url}/session/{session_id}/message",
            headers=self.headers,
            timeout=10
        )
        resp.raise_for_status()
        return resp.json()

    def wait_for_reply(self, session_id, max_wait=300, poll_interval=3):
        """Poll until we get an assistant message."""
        start = time.time()
        while (time.time() - start) < max_wait:
            messages = self.get_messages(session_id) or []
            # Find the last assistant message
            assistant_msgs = []
            for m in messages:
                info = m.get('info') or {}
                if info.get('role') == 'assistant':
                    # Extract text from parts
                    parts = info.get('parts') or m.get('parts') or []
                    text_parts = []
                    for p in parts:
                        if isinstance(p, dict) and p.get('type') == 'text':
                            text_parts.append(p.get('text', ''))
                        elif isinstance(p, str):
                            text_parts.append(p)
                    if text_parts:
                        assistant_msgs.append('\n'.join(text_parts))

            if assistant_msgs:
                # Check if session is still running
                try:
                    session_info = requests.get(
                        f"{self.base_url}/session/{session_id}",
                        headers=self.headers, timeout=5
                    ).json()
                    running = session_info.get('running') or session_info.get('busy')
                    if not running:
                        return assistant_msgs[-1]
                except Exception:
                    pass

                # If we've been waiting a while with content, return what we have
                if (time.time() - start) > 30:
                    return assistant_msgs[-1]

            time.sleep(poll_interval)

        # Timeout — return whatever we have
        messages = self.get_messages(session_id) or []
        for m in reversed(messages):
            info = m.get('info') or {}
            if info.get('role') == 'assistant':
                parts = info.get('parts') or m.get('parts') or []
                for p in parts:
                    if isinstance(p, dict) and p.get('type') == 'text' and p.get('text'):
                        return p['text']
        return None

    def delete_session(self, session_id):
        try:
            requests.delete(
                f"{self.base_url}/session/{session_id}",
                headers=self.headers, timeout=10
            )
        except Exception:
            pass


bridge = OpenCodeBridge()


class ProxyHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[proxy] {args[0]}")

    def send_cors_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')

    def respond_json(self, status, data):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_cors_headers()
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_cors_headers()
        self.end_headers()

    def do_GET(self):
        if self.path in ('/', '/health'):
            healthy = bridge.health_check()
            self.respond_json(200, {
                'status': 'ok' if healthy else 'opencode_unreachable',
                'opencode_url': OPENCODE_BASE_URL,
                'default_model': DEFAULT_MODEL,
                'opencode_connected': healthy
            })
        elif self.path == '/v1/models':
            models = [{'id': k, 'object': 'model'} for k in MODEL_MAP]
            self.respond_json(200, {'data': models})
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != '/v1/chat/completions':
            self.send_error(404, f'Unknown endpoint: {self.path}')
            return

        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)

        try:
            req = json.loads(body)
        except json.JSONDecodeError:
            self.respond_json(400, {'error': {'message': 'Invalid JSON'}})
            return

        # Resolve model
        requested_model = req.get('model', DEFAULT_MODEL)
        if requested_model in MODEL_MAP:
            model_id, provider_id = MODEL_MAP[requested_model]
        else:
            # Try to use as-is with openai provider
            model_id = requested_model
            provider_id = 'openai'

        # Extract the user prompt from messages
        messages = req.get('messages', [])
        prompt_parts = []
        for msg in messages:
            role = msg.get('role', 'user')
            content = msg.get('content', '')
            if role == 'system':
                prompt_parts.insert(0, f"[System]: {content}")
            else:
                prompt_parts.append(content)
        prompt = '\n\n'.join(prompt_parts)

        if not prompt:
            self.respond_json(400, {'error': {'message': 'No message content'}})
            return

        print(f"[proxy] -> OpenCode: model={model_id}, provider={provider_id}, prompt_len={len(prompt)}")

        session_id = None
        try:
            # Create ephemeral session
            session_id = bridge.create_session(f"chatgpt-flow-distill-{int(time.time())}")
            print(f"[proxy]    session: {session_id}")

            # Send message
            bridge.send_message(session_id, prompt, model_id, provider_id)

            # Wait for reply
            print(f"[proxy]    waiting for reply...")
            reply = bridge.wait_for_reply(session_id, max_wait=300)

            if not reply:
                self.respond_json(504, {
                    'error': {'message': 'No reply from OpenCode after 300s', 'type': 'timeout'}
                })
                return

            print(f"[proxy] <- OpenCode: reply_len={len(reply)}")

            # Return OpenAI-compatible response
            self.respond_json(200, {
                'id': f'chatcmpl-{uuid.uuid4().hex[:12]}',
                'object': 'chat.completion',
                'model': requested_model,
                'choices': [{
                    'index': 0,
                    'message': {
                        'role': 'assistant',
                        'content': reply
                    },
                    'finish_reason': 'stop'
                }],
                'usage': {
                    'prompt_tokens': len(prompt) // 4,
                    'completion_tokens': len(reply) // 4,
                    'total_tokens': (len(prompt) + len(reply)) // 4
                }
            })

        except requests.ConnectionError:
            self.respond_json(502, {
                'error': {
                    'message': f'Cannot connect to OpenCode at {OPENCODE_BASE_URL}. Is it running?',
                    'type': 'connection_error'
                }
            })
        except Exception as e:
            print(f"[proxy] ERROR: {e}")
            self.respond_json(500, {
                'error': {'message': str(e), 'type': 'server_error'}
            })
        finally:
            # Cleanup ephemeral session
            if session_id:
                bridge.delete_session(session_id)
                print(f"[proxy]    session cleaned up")


def main():
    if not OPENCODE_PASSWORD:
        print("=" * 60)
        print("WARNING: OPENCODE_PASSWORD not set!")
        print("Looked in: server/.env, project .env, context-infrastructure/.env")
        print("=" * 60)

    print(f"[proxy] OpenCode proxy starting on http://localhost:{PORT}")
    print(f"[proxy] OpenCode server: {OPENCODE_BASE_URL}")
    print(f"[proxy] Default model: {DEFAULT_MODEL}")
    print(f"[proxy] Auth: {'configured' if OPENCODE_PASSWORD else 'NOT SET'}")
    print(f"[proxy] Endpoint: POST http://localhost:{PORT}/v1/chat/completions")
    print(f"[proxy] Health:   GET  http://localhost:{PORT}/health")
    print()

    # Quick health check
    if bridge.health_check():
        print(f"[proxy] OpenCode server is reachable")
    else:
        print(f"[proxy] WARNING: Cannot reach OpenCode at {OPENCODE_BASE_URL}")
        print(f"[proxy] Start it with: opencode serve --port 4096")

    print()
    server = HTTPServer(('127.0.0.1', PORT), ProxyHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[proxy] Shutting down.")
        server.server_close()


if __name__ == '__main__':
    main()
