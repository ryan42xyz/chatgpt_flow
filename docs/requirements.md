
## [PLACEHOLDER_FOR_USER_INPUT]
✅ 第 1 步：创建最小 Chrome 插件骨架（30 分钟）

你只需要这些文件：

sidecar/
├── manifest.json
├── content.js
├── panel.html
├── panel.js
└── styles.css

manifest.json（最小可用）
{
  "manifest_version": 3,
  "name": "LLM Sidecar Timeline",
  "version": "0.1.0",
  "permissions": ["storage", "activeTab", "scripting"],
  "host_permissions": ["https://chat.openai.com/*"],
  "content_scripts": [
    {
      "matches": ["https://chat.openai.com/*"],
      "js": ["content.js"]
    }
  ],
  "action": {
    "default_popup": "panel.html"
  }
}


👉 到这里你已经能被 Chrome 加载了。

✅ 第 2 步：拦截 ChatGPT 对话（这是最关键的一步）

不要想 API，不要想官方接口。

直接干 DOM。

在 content.js 里：

你要抓的是什么？

user 消息节点

assistant 消息节点

每一轮完成后触发

极简思路（伪代码）
const observer = new MutationObserver(() => {
  const turns = extractTurnsFromDOM()
  saveTurns(turns)
})

observer.observe(document.body, {
  childList: true,
  subtree: true
})

extractTurnsFromDOM 的 MVP 版本

你只做一件事：

找所有 message block

读 innerText

打上 role + timestamp

不去理解，不去拆句，不去聪明。

你此时做的是：
👉 对话 WAL（write-ahead log）

✅ 第 3 步：定义“原始对话日志”结构（不要直接做 extraction）

这是一个非常重要的克制点。

你先存这个：

{
  "conversation_id": "uuid",
  "turn_id": 12,
  "role": "user | assistant",
  "timestamp": "2025-01-01T12:00:00Z",
  "raw_text": "完整原文"
}


📌 这一层绝对不允许丢信息
📌 这是你未来一切能力的地基

✅ 第 4 步：加一个「Extract」按钮（人工触发）

不要自动抽取。

在 panel.html 里：

<button id="extract">Extract Timeline</button>
<pre id="output"></pre>


点击之后：

从 chrome.storage 里读 raw turns

拼成 prompt

调 ChatGPT API（或你已有方式）

得到 JSON-only extraction

✅ 第 5 步：用一个“极度保守”的 Extraction Prompt（MVP 版）

你现在的 prompt 必须反直觉地“很笨”。

示例（可以直接用）：

You are a labeling tool.

Task:
Extract ONLY explicit information from the conversation.
Do NOT summarize.
Do NOT infer.
Do NOT merge ideas.

For each item, classify it into ONE of:
- fact
- assumption
- concept
- constraint
- question
- claim
- revision
- unresolved

Output ONLY valid JSON array.


输入：
👉 raw conversation turns
输出：
👉 extraction events（JSON）

✅ 第 6 步：存 Timeline Events（append-only）

存这个结构（MVP 简化版）：

{
  "event_id": "uuid",
  "turn_id": 12,
  "role": "user",
  "event_type": "assumption",
  "text": "LLM 的不稳定性来自概率生成",
  "status": "open"
}


不要 relations，不要 scope，不要 fancy。

你现在要的是：
👉 不坍缩 + 可回放

✅ 第 7 步：做一个“时间线视图”（这一步会让你第一次感到爽）

在 panel.html 里直接渲染：

[Turn 3][assumption] LLM 的不稳定性来自概率生成
[Turn 6][constraint] 不接受 summary
[Turn 9][question] 如何工程化对抗信息坍缩？


📌 注意：

不是聊天 UI

不是总结

是“发生了什么”

到这一步，你已经有一个质变级 MVP。