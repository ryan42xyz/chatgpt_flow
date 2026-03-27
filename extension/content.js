// ChatGPT Flow - Content Script
// Captures ChatGPT conversation messages from the DOM

(function() {
  'use strict';

  const LOG_PREFIX = '[ChatGPT Flow]';
  let CONVERSATION_ID = getConversationId();
  let rebuildTimer = null;

  // --- Conversation ID ---

  function getConversationId() {
    // Extract from URL path: /c/<uuid>
    const pathMatch = window.location.pathname.match(/\/c\/([a-f0-9-]+)/i);
    if (pathMatch) return pathMatch[1];

    // Fallback: query parameter
    const param = new URLSearchParams(window.location.search).get('conversation_id');
    if (param) return param;

    // Last resort: generate
    return `conv_${Date.now()}_${Math.random().toString(36).slice(2, 11)}`;
  }

  // --- Conversation Title ---

  function getConversationTitle() {
    // Method 1: Active nav item in sidebar (most reliable for specific conversation)
    const activeNav = document.querySelector('nav a[class*="bg-"]');
    if (activeNav) {
      const text = activeNav.textContent.trim();
      if (text.length > 0 && text.length < 200) return text;
    }

    // Method 2: Page title (usually "ChatGPT" or the conversation title)
    const pageTitle = document.title.replace(/\s*[-|]\s*ChatGPT.*$/i, '').trim();
    if (pageTitle.length > 0 && pageTitle !== 'ChatGPT') return pageTitle;

    // Method 3: First user message (truncated)
    const firstUser = document.querySelector('[data-message-author-role="user"]');
    if (firstUser) {
      const text = (firstUser.textContent || '').trim().substring(0, 80);
      if (text.length > 0) return text;
    }

    return 'Untitled Conversation';
  }

  // --- DOM Message Extraction ---

  function extractMessageFromNode(node) {
    let el = node.querySelector('[data-message-author-role]');
    if (!el) {
      const attr = node.getAttribute && node.getAttribute('data-message-author-role');
      if (attr === 'user' || attr === 'assistant') el = node;
    }
    if (!el) {
      const matches = node.matches && (
        node.matches('[data-testid*="conversation-turn"]') ||
        node.matches('article') ||
        node.matches('div[class*="group"]')
      );
      if (matches) el = node;
    }
    if (!el) el = node;

    // Determine role (multiple strategies)
    const role = detectRole(el);
    if (!role) return null;

    // Extract text content
    const rawText = extractText(el);
    if (!rawText) return null;

    return { role, rawText };
  }

  function detectRole(el) {
    // data-message-author-role attribute (most reliable)
    const attr = el.getAttribute('data-message-author-role');
    if (attr === 'user' || attr === 'assistant') return attr;

    // Search children
    const child = el.querySelector('[data-message-author-role]');
    if (child) {
      const r = child.getAttribute('data-message-author-role');
      if (r === 'user' || r === 'assistant') return r;
    }

    // Class name hints
    const cls = (el.className || '').toString().toLowerCase();
    if (cls.includes('user')) return 'user';
    if (cls.includes('assistant')) return 'assistant';

    // Test ID hints
    if (el.querySelector('[data-testid*="user"]')) return 'user';
    if (el.querySelector('[data-testid*="assistant"]')) return 'assistant';

    // Parent check
    if (el.parentElement) {
      const parentAttr = el.parentElement.getAttribute('data-message-author-role');
      if (parentAttr === 'user' || parentAttr === 'assistant') return parentAttr;
    }

    return null;
  }

  function extractText(el) {
    const contentSelectors = [
      'div[class*="markdown"]',
      'div[class*="prose"]',
      'div[class*="message"]',
      '[data-message-content]',
      'div[class*="text"]'
    ];

    let text = '';
    for (const sel of contentSelectors) {
      const nodes = el.querySelectorAll(sel);
      if (nodes.length > 0) {
        text = Array.from(nodes)
          .map(n => {
            const clone = n.cloneNode(true);
            clone.querySelectorAll('button, [role="button"], .copy-button, .action-button').forEach(b => b.remove());
            return (clone.textContent || '').trim();
          })
          .filter(t => t.length > 0)
          .join('\n');
        if (text.length > 0) break;
      }
    }

    if (!text) {
      const clone = el.cloneNode(true);
      clone.querySelectorAll('button, [role="button"], svg, nav, header, footer').forEach(e => e.remove());
      text = (clone.textContent || '').trim();
    }

    // Normalize whitespace
    text = text.replace(/\r\n/g, '\n').replace(/[ \t]+/g, ' ').replace(/\n{3,}/g, '\n\n').trim();
    return text || null;
  }

  function getMessageElements() {
    const selectorGroups = [
      ['[data-message-author-role]', '[data-testid*="conversation-turn"]', '[data-testid*="turn"]'],
      ['article[class*="group"]', 'div[data-message-author-role]', 'div[id*="message-"]', 'div[id*="conversation-turn-"]'],
      ['div[class*="group"][class*="w-full"]', 'div[class*="group"]', 'div[role="article"]', 'article']
    ];

    const filterTopLevel = (nodes, selectorList) =>
      nodes.filter(n => !n.parentElement || !n.parentElement.closest(selectorList));

    for (const group of selectorGroups) {
      const sel = group.join(',');
      const nodes = Array.from(document.querySelectorAll(sel));
      if (nodes.length > 0) {
        const filtered = filterTopLevel(nodes, sel);
        if (filtered.length > 0) return filtered;
      }
    }

    return [];
  }

  function extractTurnsFromDOM() {
    const elements = getMessageElements();
    const messages = [];
    const seen = new Set();

    for (const el of elements) {
      try {
        const msg = extractMessageFromNode(el);
        if (msg && !seen.has(msg.rawText)) {
          seen.add(msg.rawText);
          messages.push(msg);
        }
      } catch (e) {
        // Skip problematic elements
      }
    }

    return messages;
  }

  // --- Storage ---

  async function saveTurns(turns) {
    const storageKey = `raw_turns_${CONVERSATION_ID}`;
    const title = getConversationTitle();
    const now = new Date().toISOString();

    await chrome.storage.local.set({ [storageKey]: turns });

    // Update conversation index
    const indexResult = await chrome.storage.local.get(['conversation_index']);
    const index = indexResult.conversation_index || {};
    index[CONVERSATION_ID] = {
      title,
      turn_count: turns.length,
      last_updated: now,
      url: window.location.href
    };
    await chrome.storage.local.set({ conversation_index: index });

    console.log(`${LOG_PREFIX} Saved ${turns.length} turns for "${title}"`);
  }

  async function rebuildTurns() {
    const messages = extractTurnsFromDOM();
    if (messages.length === 0) return;

    const now = new Date().toISOString();
    const turns = messages.map((msg, i) => ({
      conversation_id: CONVERSATION_ID,
      turn_id: i + 1,
      role: msg.role,
      timestamp: now,
      raw_text: msg.rawText
    }));

    await saveTurns(turns);
  }

  function scheduleRebuild() {
    if (rebuildTimer) clearTimeout(rebuildTimer);
    rebuildTimer = setTimeout(rebuildTurns, 500);
  }

  // --- MutationObserver ---

  function initializeObserver() {
    const observer = new MutationObserver((mutations) => {
      let shouldProcess = false;
      for (const mutation of mutations) {
        for (const node of mutation.addedNodes) {
          if (node.nodeType === Node.ELEMENT_NODE) {
            if (node.getAttribute('data-message-author-role') ||
                (node.querySelector && (
                  node.querySelector('[data-message-author-role]') ||
                  node.querySelector('[data-testid*="conversation-turn"]')
                ))) {
              shouldProcess = true;
              break;
            }
          }
        }
        if (shouldProcess) break;
      }
      if (shouldProcess) scheduleRebuild();
    });

    observer.observe(document.body, { childList: true, subtree: true });
    console.log(`${LOG_PREFIX} Observer initialized for: ${CONVERSATION_ID}`);

    // Process existing messages with retries (ChatGPT loads dynamically)
    const tryProcess = () => {
      if (extractTurnsFromDOM().length > 0) scheduleRebuild();
    };
    setTimeout(tryProcess, 1000);
    setTimeout(tryProcess, 3000);
    setTimeout(tryProcess, 6000);
  }

  // --- URL Change Detection ---

  function observeLocationChanges() {
    let lastHref = window.location.href;

    const check = () => {
      if (window.location.href !== lastHref) {
        lastHref = window.location.href;
        CONVERSATION_ID = getConversationId();
        scheduleRebuild();
      }
    };

    const origPush = history.pushState;
    const origReplace = history.replaceState;
    history.pushState = function() { origPush.apply(this, arguments); check(); };
    history.replaceState = function() { origReplace.apply(this, arguments); check(); };
    window.addEventListener('popstate', check);
    setInterval(check, 2000);
  }

  // --- Sidecar Panel ---

  let sidecarPanel = null;
  let isSidecarVisible = false;

  function createSidecarPanel() {
    if (document.getElementById('chatgpt-flow-panel')) return;

    const container = document.createElement('div');
    container.id = 'chatgpt-flow-panel';
    container.style.cssText = `
      position: fixed; top: 0; right: 0; width: 360px; height: 100vh;
      z-index: 999999; background: white;
      box-shadow: -2px 0 10px rgba(0,0,0,0.15);
      display: none; flex-direction: column;
    `;

    const header = document.createElement('div');
    header.style.cssText = `
      padding: 10px 14px; border-bottom: 1px solid #e0e0e0;
      display: flex; justify-content: space-between; align-items: center;
      background: #f8f9fa; flex-shrink: 0;
    `;

    const title = document.createElement('span');
    title.textContent = 'ChatGPT Flow';
    title.style.cssText = 'font-size: 14px; font-weight: 600; color: #1a1a1a;';

    const closeBtn = document.createElement('button');
    closeBtn.textContent = '\u00d7';
    closeBtn.style.cssText = `
      background: none; border: none; font-size: 20px; cursor: pointer;
      color: #666; padding: 0; width: 28px; height: 28px;
      display: flex; align-items: center; justify-content: center; border-radius: 4px;
    `;
    closeBtn.onmouseover = () => closeBtn.style.background = '#e0e0e0';
    closeBtn.onmouseout = () => closeBtn.style.background = 'none';
    closeBtn.onclick = () => toggleSidecar();

    header.appendChild(title);
    header.appendChild(closeBtn);

    const iframe = document.createElement('iframe');
    iframe.id = 'chatgpt-flow-iframe';
    iframe.style.cssText = 'width: 100%; flex: 1; min-height: 0; border: none;';
    iframe.src = chrome.runtime.getURL('panel.html');

    container.appendChild(header);
    container.appendChild(iframe);
    document.body.appendChild(container);
    sidecarPanel = container;
  }

  function toggleSidecar() {
    if (!sidecarPanel) createSidecarPanel();
    isSidecarVisible = !isSidecarVisible;
    sidecarPanel.style.display = isSidecarVisible ? 'flex' : 'none';

    // Push ChatGPT main content to make room
    const main = document.querySelector('main') || document.querySelector('[role="main"]');
    if (main) {
      main.style.transition = 'margin-right 0.2s ease';
      main.style.marginRight = isSidecarVisible ? '360px' : '0';
    }
  }

  // --- Message Listener ---

  chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    if (request.action === 'toggleSidecar') {
      toggleSidecar();
      sendResponse({ success: true, visible: isSidecarVisible });
      return true;
    }
    if (request.action === 'refreshMessages') {
      rebuildTurns().then(() => {
        const count = extractTurnsFromDOM().length;
        sendResponse({ success: true, count, conversation_id: CONVERSATION_ID });
      });
      return true;
    }
    if (request.action === 'getConversationId') {
      sendResponse({
        success: true,
        conversation_id: CONVERSATION_ID,
        title: getConversationTitle()
      });
      return true;
    }
    return false;
  });

  // --- Init ---

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
      initializeObserver();
      observeLocationChanges();
    });
  } else {
    initializeObserver();
    observeLocationChanges();
  }

})();
