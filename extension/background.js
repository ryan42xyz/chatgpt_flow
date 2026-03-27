// ChatGPT Flow - Background Script
// Handles keyboard shortcuts and extension icon click

const CHATGPT_URLS = [
  'https://chat.openai.com/*',
  'https://chatgpt.com/*',
  'https://www.chatgpt.com/*'
];

function togglePanel(tabId) {
  chrome.tabs.sendMessage(tabId, { action: 'toggleSidecar' }, () => {
    if (chrome.runtime.lastError) {
      // Content script not loaded on this page
    }
  });
}

// Keyboard shortcut: Cmd+Shift+S
chrome.commands.onCommand.addListener((command) => {
  if (command === 'toggle-sidecar') {
    chrome.tabs.query({ active: true, currentWindow: true, url: CHATGPT_URLS }, (tabs) => {
      if (tabs.length > 0) {
        togglePanel(tabs[0].id);
      } else {
        // Try any ChatGPT tab
        chrome.tabs.query({ url: CHATGPT_URLS }, (allTabs) => {
          if (allTabs.length > 0) togglePanel(allTabs[0].id);
        });
      }
    });
  }
});

// Extension icon click
chrome.action.onClicked.addListener((tab) => {
  if (tab.url && (tab.url.includes('chatgpt.com') || tab.url.includes('chat.openai.com'))) {
    togglePanel(tab.id);
  }
});
