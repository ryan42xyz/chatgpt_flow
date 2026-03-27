// ChatGPT Flow - Panel Script
// Primary: Markdown download | Secondary: Distillation via LLM

(function() {
  'use strict';

  // --- DOM refs ---
  const convTitleEl = document.getElementById('convTitle');
  const turnCountEl = document.getElementById('turnCount');
  const convIdEl = document.getElementById('convId');
  const downloadBtn = document.getElementById('downloadBtn');
  const downloadAllBtn = document.getElementById('downloadAllBtn');
  const refreshBtn = document.getElementById('refreshBtn');
  const convListEl = document.getElementById('convList');
  const previewSection = document.getElementById('previewSection');
  const previewBox = document.getElementById('previewBox');
  const statusBar = document.getElementById('statusBar');
  const distillBtn = document.getElementById('distillBtn');
  const downloadDistillBtn = document.getElementById('downloadDistillBtn');
  const opencodeUrlInput = document.getElementById('opencodeUrl');
  const modelNameInput = document.getElementById('modelName');
  const distillOutput = document.getElementById('distillOutput');
  const distillContent = document.getElementById('distillContent');
  const distillLog = document.getElementById('distillLog');

  // OpenCode auth
  const OPENCODE_USERNAME = 'opencode';
  const OPENCODE_PASSWORD = 'd60270e53f7786ce6f601d72747cde17';

  let currentConversationId = null;
  let currentTitle = null;
  let rawTurns = [];
  let lastDistillResult = null;

  // --- Settings persistence ---
  async function loadSettings() {
    const result = await chrome.storage.local.get(['distill_opencode_url', 'distill_model']);
    if (result.distill_opencode_url) opencodeUrlInput.value = result.distill_opencode_url;
    if (result.distill_model) modelNameInput.value = result.distill_model;
  }

  async function saveSettings() {
    await chrome.storage.local.set({
      distill_opencode_url: opencodeUrlInput.value,
      distill_model: modelNameInput.value
    });
  }

  // --- Status ---
  function setStatus(msg, type = 'info') {
    statusBar.textContent = msg;
    statusBar.className = 'status-bar ' + type;
    if (type !== 'error') {
      setTimeout(() => { if (statusBar.textContent === msg) statusBar.textContent = ''; }, 5000);
    }
  }

  // --- Get conversation info from content script ---
  async function getConversationInfo() {
    try {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (!tab || !tab.url) return null;
      if (!tab.url.includes('chat.openai.com') && !tab.url.includes('chatgpt.com')) return null;

      return new Promise((resolve) => {
        chrome.tabs.sendMessage(tab.id, { action: 'getConversationId' }, (resp) => {
          if (chrome.runtime.lastError || !resp || !resp.success) {
            resolve(null);
            return;
          }
          resolve({ id: resp.conversation_id, title: resp.title });
        });
      });
    } catch { return null; }
  }

  // --- Load turns from storage ---
  async function loadRawTurns() {
    const info = await getConversationInfo();
    if (info) {
      currentConversationId = info.id;
      currentTitle = info.title;
    }

    if (!currentConversationId) {
      convTitleEl.textContent = 'No active conversation';
      turnCountEl.textContent = '0 messages';
      return [];
    }

    const key = `raw_turns_${currentConversationId}`;
    const result = await chrome.storage.local.get([key]);
    const turns = result[key] || [];

    convTitleEl.textContent = currentTitle || 'Untitled';
    turnCountEl.textContent = `${turns.length} messages`;
    convIdEl.textContent = currentConversationId.substring(0, 12) + '...';
    convIdEl.title = currentConversationId;

    return turns;
  }

  // --- Refresh from content script ---
  async function refreshMessages() {
    setStatus('Refreshing...');
    try {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (!tab) { setStatus('No active tab', 'error'); return; }

      await new Promise((resolve) => {
        chrome.tabs.sendMessage(tab.id, { action: 'refreshMessages' }, () => resolve());
      });

      await new Promise(r => setTimeout(r, 600));
      rawTurns = await loadRawTurns();
      await loadConversationList();
      setStatus(`Captured ${rawTurns.length} messages`);
    } catch (e) {
      setStatus('Refresh failed: ' + e.message, 'error');
    }
  }

  // --- Download current conversation ---
  function downloadCurrent() {
    if (rawTurns.length === 0) {
      setStatus('No messages to download. Click Refresh first.', 'error');
      return;
    }

    const metadata = {
      title: currentTitle || 'Untitled',
      conversation_id: currentConversationId,
      date: new Date().toISOString().split('T')[0]
    };

    MarkdownExporter.exportConversation(rawTurns, metadata);
    setStatus(`Downloaded ${rawTurns.length} messages as Markdown`);
  }

  // --- Download all conversations ---
  async function downloadAll() {
    const indexResult = await chrome.storage.local.get(['conversation_index']);
    const index = indexResult.conversation_index || {};
    const ids = Object.keys(index);

    if (ids.length === 0) {
      setStatus('No saved conversations', 'error');
      return;
    }

    setStatus(`Downloading ${ids.length} conversations...`);

    const conversations = [];
    for (const id of ids) {
      const key = `raw_turns_${id}`;
      const result = await chrome.storage.local.get([key]);
      const turns = result[key] || [];
      if (turns.length > 0) {
        conversations.push({
          turns,
          metadata: {
            title: index[id].title || 'Untitled',
            conversation_id: id,
            date: (index[id].last_updated || '').split('T')[0] || new Date().toISOString().split('T')[0]
          }
        });
      }
    }

    await MarkdownExporter.exportAll(conversations);
    setStatus(`Downloaded ${conversations.length} conversations`);
  }

  // --- Conversation list ---
  async function loadConversationList() {
    const indexResult = await chrome.storage.local.get(['conversation_index']);
    const index = indexResult.conversation_index || {};
    const entries = Object.entries(index);

    if (entries.length === 0) {
      convListEl.innerHTML = '<div class="empty-state">No conversations captured yet</div>';
      return;
    }

    entries.sort((a, b) => (b[1].last_updated || '').localeCompare(a[1].last_updated || ''));

    convListEl.innerHTML = entries.map(([id, meta]) => {
      const title = meta.title || 'Untitled';
      const count = meta.turn_count || 0;
      const date = (meta.last_updated || '').split('T')[0] || '--';
      const isActive = id === currentConversationId;
      return `
        <div class="conv-item ${isActive ? 'active' : ''}" data-id="${id}">
          <div class="conv-item-title">${escapeHtml(title)}</div>
          <div class="conv-item-meta">${count} msgs | ${date}</div>
        </div>
      `;
    }).join('');

    convListEl.querySelectorAll('.conv-item').forEach(el => {
      el.addEventListener('click', async () => {
        const id = el.dataset.id;
        const meta = index[id];
        const key = `raw_turns_${id}`;
        const result = await chrome.storage.local.get([key]);
        const turns = result[key] || [];
        if (turns.length === 0) {
          setStatus('No messages in this conversation', 'error');
          return;
        }
        MarkdownExporter.exportConversation(turns, {
          title: meta.title || 'Untitled',
          conversation_id: id,
          date: (meta.last_updated || '').split('T')[0]
        });
        setStatus(`Downloaded "${meta.title || 'Untitled'}"`);
      });
    });
  }

  // ===== DISTILLATION (Direct OpenCode) =====

  function logAppend(msg) {
    distillLog.style.display = 'block';
    const ts = new Date().toLocaleTimeString('en-US', { hour12: false });
    distillLog.textContent += `[${ts}] ${msg}\n`;
    distillLog.scrollTop = distillLog.scrollHeight;
  }

  function logClear() {
    distillLog.textContent = '';
    distillLog.style.display = 'none';
  }

  function opencodeHeaders() {
    const creds = btoa(`${OPENCODE_USERNAME}:${OPENCODE_PASSWORD}`);
    return { 'Authorization': `Basic ${creds}`, 'Content-Type': 'application/json' };
  }

  function buildDistillPrompt(turns) {
    const text = turns.map(t => `[${t.role.toUpperCase()}] ${t.raw_text}`).join('\n\n');
    return `You are a distillation engine. Your job is NOT to summarize — it is to extract the essential intellectual residue from a conversation.

RULES:
1. Do NOT summarize or paraphrase the conversation flow.
2. Extract what was LEARNED, DECIDED, DISCOVERED, or left UNRESOLVED.
3. Preserve original phrasing when it captures an insight precisely.
4. Identify tensions, contradictions, and shifts in thinking.
5. Be concise — each insight should be 1-3 sentences max.
6. If code, configs, or commands were discussed, extract the final/correct versions.

OUTPUT STRUCTURE (use exactly these Markdown headings):

## Core Insights
Fundamental truths, principles, or mental models that emerged.

## Key Decisions
Choices made and rationale. Format: "Decision: X — because Y"

## Mental Model Shifts
What was believed before vs. after.

## Actionable Takeaways
Concrete next steps, commands, configurations, or patterns.

## Open Tensions
Unresolved questions, trade-offs not settled.

## Artifacts
Code snippets, configs, URLs worth preserving verbatim.

---

CONVERSATION:

${text}

---

Produce the distillation now. Be precise and dense — this is reference material, not a narrative.`;
  }

  // --- OpenCode Direct Client ---
  async function opencodeDistill(prompt) {
    const baseUrl = opencodeUrlInput.value.trim() || 'http://localhost:4096';
    const modelSpec = modelNameInput.value.trim() || 'firmware/gpt-5-4';
    const headers = opencodeHeaders();

    // Parse model: "provider/model" or just "model"
    let providerID, modelID;
    if (modelSpec.includes('/')) {
      [providerID, modelID] = modelSpec.split('/', 2);
    } else {
      providerID = 'openai';
      modelID = modelSpec;
    }

    // 1. Health check
    logAppend(`Connecting to OpenCode: ${baseUrl}`);
    try {
      const hResp = await fetch(`${baseUrl}/session`, { headers, method: 'GET' });
      if (!hResp.ok) throw new Error(`${hResp.status}`);
      logAppend('OpenCode connected');
    } catch (e) {
      throw new Error(`Cannot reach OpenCode at ${baseUrl} (${e.message}). Is it running?`);
    }

    // 2. Create session
    logAppend('Creating session...');
    const createResp = await fetch(`${baseUrl}/session`, {
      method: 'POST', headers,
      body: JSON.stringify({ title: `distill-${Date.now()}` })
    });
    if (!createResp.ok) throw new Error(`Session create failed: ${createResp.status}`);
    const sessionId = (await createResp.json()).id;
    logAppend(`Session: ${sessionId.substring(0, 20)}...`);

    // 3. Send message
    logAppend(`Sending to ${providerID}/${modelID} (${prompt.length} chars)...`);
    const startTime = Date.now();
    const ticker = setInterval(() => {
      const s = Math.round((Date.now() - startTime) / 1000);
      distillBtn.textContent = `Distilling... (${s}s)`;
    }, 1000);

    try {
      const msgResp = await fetch(`${baseUrl}/session/${sessionId}/message`, {
        method: 'POST', headers,
        body: JSON.stringify({
          parts: [{ type: 'text', text: prompt }],
          model: { modelID, providerID },
          agent: 'build'
        })
      });

      if (!msgResp.ok) {
        const errText = await msgResp.text();
        throw new Error(`Message send failed ${msgResp.status}: ${errText.substring(0, 200)}`);
      }
      logAppend('Message sent, waiting for reply...');

      // 4. Poll for assistant reply
      const reply = await pollForReply(baseUrl, sessionId, headers, startTime);
      clearInterval(ticker);

      const elapsed = ((Date.now() - startTime) / 1000).toFixed(1);
      logAppend(`Reply received (${elapsed}s) | ${reply.length} chars`);
      return reply;

    } catch (e) {
      clearInterval(ticker);
      throw e;
    } finally {
      // 5. Cleanup session
      try {
        await fetch(`${baseUrl}/session/${sessionId}`, { method: 'DELETE', headers });
        logAppend('Session cleaned up');
      } catch { /* ignore */ }
    }
  }

  async function pollForReply(baseUrl, sessionId, headers, startTime) {
    const maxWait = 300000; // 5 min
    const pollInterval = 3000;

    while ((Date.now() - startTime) < maxWait) {
      await new Promise(r => setTimeout(r, pollInterval));

      const resp = await fetch(`${baseUrl}/session/${sessionId}/message`, { headers });
      if (!resp.ok) continue;
      const messages = await resp.json();

      // Find assistant messages — parts is at message top level (m.parts), role is in m.info.role
      for (const m of [...messages].reverse()) {
        const role = (m.info || {}).role;
        if (role !== 'assistant') continue;
        const parts = m.parts || [];
        const textParts = parts
          .filter(p => p && p.type === 'text' && (p.text || '').trim())
          .map(p => p.text);
        if (textParts.length > 0) {
          const text = textParts.join('\n');
          // Check if session finished (agent done)
          const finish = (m.info || {}).finish;
          if (finish && finish !== 'running') {
            return text;
          }
          // If we've waited 15s+ with content, return it
          if ((Date.now() - startTime) > 15000) {
            return text;
          }
        }
      }

      const elapsed = Math.round((Date.now() - startTime) / 1000);
      if (elapsed % 9 === 0) logAppend(`Polling... (${elapsed}s, ${messages.length} msgs)`);
    }

    throw new Error('No reply after 5 minutes');
  }

  // --- Run distillation ---
  async function runDistill() {
    if (rawTurns.length === 0) {
      setStatus('No messages. Click Refresh first.', 'error');
      return;
    }

    logClear();
    distillBtn.disabled = true;
    distillBtn.textContent = 'Distilling...';
    distillOutput.style.display = 'none';
    setStatus('Distilling conversation...');
    saveSettings();

    logAppend(`Starting distillation: ${rawTurns.length} messages`);

    try {
      const prompt = buildDistillPrompt(rawTurns);
      logAppend(`Prompt built: ${prompt.length} chars`);

      const result = await opencodeDistill(prompt);

      lastDistillResult = result;
      logAppend('Rendering...');
      renderDistillResult(result);
      distillOutput.style.display = 'block';

      logAppend('Auto-downloading...');
      downloadDistill();

      setStatus('Distillation complete — file downloaded');
      logAppend('Done.');
    } catch (e) {
      logAppend(`FAILED: ${e.message}`);
      setStatus('Distillation failed: ' + e.message, 'error');
    } finally {
      distillBtn.disabled = false;
      distillBtn.textContent = 'Distill Conversation';
    }
  }

  // --- Render distillation result ---
  function renderDistillResult(markdown) {
    // Simple markdown-to-HTML: headings, bold, lists, code blocks
    let html = escapeHtml(markdown);

    // Code blocks (``` ... ```)
    html = html.replace(/```(\w*)\n([\s\S]*?)```/g, '<pre class="code-block"><code>$2</code></pre>');

    // Headings
    html = html.replace(/^### (.+)$/gm, '<h5>$1</h5>');
    html = html.replace(/^## (.+)$/gm, '<h4>$1</h4>');
    html = html.replace(/^# (.+)$/gm, '<h3>$1</h3>');

    // Bold
    html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');

    // List items
    html = html.replace(/^- (.+)$/gm, '<li>$1</li>');
    // Wrap consecutive <li> in <ul>
    html = html.replace(/((?:<li>.*<\/li>\n?)+)/g, '<ul>$1</ul>');

    // Horizontal rules
    html = html.replace(/^---$/gm, '<hr>');

    // Paragraphs (double newlines)
    html = html.replace(/\n\n/g, '</p><p>');
    html = '<p>' + html + '</p>';
    // Clean up empty paragraphs
    html = html.replace(/<p>\s*<\/p>/g, '');

    distillContent.innerHTML = html;
  }

  // --- Download distillation as markdown ---
  function downloadDistill() {
    if (!lastDistillResult) {
      setStatus('No distillation to download', 'error');
      return;
    }

    const title = currentTitle || 'Untitled';
    const date = new Date().toISOString().split('T')[0];
    const header = `# Distillation: ${title}\n\n**Source**: ChatGPT conversation \`${currentConversationId}\`\n**Date**: ${date}\n**Model**: ${modelNameInput.value || 'unknown'}\n\n---\n\n`;
    const content = header + lastDistillResult;
    const filename = `distill_${title.toLowerCase().replace(/[^a-z0-9\u4e00-\u9fff]+/gi, '_').substring(0, 60)}_${date}.md`;

    MarkdownExporter.downloadFile(content, filename);
    setStatus('Downloaded distillation');
  }

  // --- Utility ---
  function escapeHtml(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  }

  // --- Event bindings ---
  downloadBtn.addEventListener('click', downloadCurrent);
  downloadAllBtn.addEventListener('click', downloadAll);
  refreshBtn.addEventListener('click', refreshMessages);
  distillBtn.addEventListener('click', runDistill);
  downloadDistillBtn.addEventListener('click', downloadDistill);

  [opencodeUrlInput, modelNameInput].forEach(el => {
    el.addEventListener('change', saveSettings);
  });

  // --- Init ---
  (async () => {
    await loadSettings();
    rawTurns = await loadRawTurns();
    await loadConversationList();
    if (rawTurns.length > 0) {
      setStatus(`Ready: ${rawTurns.length} messages captured`);
    }
  })();

})();
