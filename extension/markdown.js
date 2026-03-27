// ChatGPT Flow - Markdown Conversion Module
// Converts captured conversation turns into clean Markdown format

const MarkdownExporter = {
  /**
   * Convert an array of turns into a Markdown string.
   * @param {Array} turns - Array of {role, raw_text, turn_id, timestamp}
   * @param {Object} metadata - {title, conversation_id, date}
   * @returns {string} Markdown content
   */
  turnsToMarkdown(turns, metadata = {}) {
    const title = metadata.title || 'ChatGPT Conversation';
    const date = metadata.date || new Date().toISOString().split('T')[0];
    const convId = metadata.conversation_id || 'unknown';
    const turnCount = turns.length;

    const lines = [];

    // Header
    lines.push(`# ${title}`);
    lines.push('');
    lines.push(`**Date**: ${date}`);
    lines.push(`**Conversation ID**: ${convId}`);
    lines.push(`**Messages**: ${turnCount}`);
    lines.push('');
    lines.push('---');
    lines.push('');

    // Messages
    for (const turn of turns) {
      const roleLabel = turn.role === 'user' ? 'User' : 'Assistant';
      lines.push(`### ${roleLabel}`);
      lines.push('');
      lines.push(turn.raw_text.trim());
      lines.push('');
      lines.push('---');
      lines.push('');
    }

    return lines.join('\n');
  },

  /**
   * Generate a safe filename from a conversation title.
   * @param {string} title
   * @param {string} date
   * @returns {string}
   */
  toFilename(title, date) {
    const safe = (title || 'conversation')
      .toLowerCase()
      .replace(/[^a-z0-9\u4e00-\u9fff]+/gi, '_')
      .replace(/^_|_$/g, '')
      .substring(0, 80);
    const d = date || new Date().toISOString().split('T')[0];
    return `chatgpt_${safe}_${d}.md`;
  },

  /**
   * Trigger a file download in the browser.
   * @param {string} content - File content
   * @param {string} filename - Download filename
   */
  downloadFile(content, filename) {
    const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  },

  /**
   * Export a single conversation as Markdown and trigger download.
   * @param {Array} turns
   * @param {Object} metadata
   */
  exportConversation(turns, metadata = {}) {
    const md = this.turnsToMarkdown(turns, metadata);
    const filename = this.toFilename(metadata.title, metadata.date);
    this.downloadFile(md, filename);
  },

  /**
   * Export multiple conversations as individual Markdown files bundled in a single download.
   * Since we can't create zips without a library, we download them sequentially with a small delay.
   * @param {Array} conversations - Array of {turns, metadata}
   */
  async exportAll(conversations) {
    for (let i = 0; i < conversations.length; i++) {
      const { turns, metadata } = conversations[i];
      this.exportConversation(turns, metadata);
      // Small delay between downloads to avoid browser blocking
      if (i < conversations.length - 1) {
        await new Promise(r => setTimeout(r, 300));
      }
    }
  }
};
