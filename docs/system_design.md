---
id: llm_sidecar_timeline_system_design
version: 1.0
language: zh-CN
purpose: "Chrome Extension System Design - LLM Sidecar Timeline"
---

## [PART_1:REQUIREMENTS]

- **CORE_PROBLEM**: 
  - 解决 ChatGPT 对话信息在时间维度上的"坍缩"问题，通过拦截 DOM 变化记录原始对话，并提取结构化时间线事件，实现对话的"可回放"和"不丢失"能力

- **BAD_CASES_PREVENTED**: 
  - 对话信息在后续总结中被合并/丢失
  - 无法追溯某个假设/约束是在哪一轮对话中提出的
  - 无法区分"明确陈述"与"推断结论"
  - 时间线被压缩成单一总结，失去演进过程

- **DATA_GUARANTEES**: 
  - 原始对话文本（raw_text）绝对不丢失（append-only 存储）
  - 每个 turn 的 role、timestamp 完整记录
  - 提取事件与原始 turn 的关联关系（turn_id）可追溯
  - 所有事件状态（open/resolved）可审计

- **OUT_OF_SCOPE**: 
  - 不自动触发提取（需人工点击按钮）
  - 不处理多标签页同步（单标签页独立运行）
  - 不提供关系图谱（仅时间线视图）
  - 不提供总结功能（仅提取不合并）
  - 不处理代码块/图片等富媒体内容（仅文本）

- **PRIMARY_SCENARIOS**: 
  - **Who**: 需要追踪 LLM 对话演进过程的工程师/研究者
  - **When**: 在 ChatGPT 网页版进行长时间对话时
  - **How**: 打开扩展面板，点击 Extract 按钮，查看时间线视图

- **USAGE_CADENCE**: 
  - 事件驱动：DOM 变化时自动记录原始对话
  - 人工触发：用户主动点击 Extract 按钮进行提取
  - 长期运行：扩展在后台持续监听 DOM 变化

- **SUCCESS_CRITERIA**:
  - **SUCCESS_DEFINITION**: 
    - 能够捕获 ChatGPT 页面上的所有 user/assistant 消息
    - 点击 Extract 后能正确提取事件并显示在时间线视图
    - 原始对话数据完整保存，可回放任意 turn
  - **FAILURE_DEFINITION**: 
    - DOM 选择器失效（ChatGPT UI 更新导致无法识别消息节点）
    - 提取 API 调用失败或返回非 JSON 格式
    - 存储空间不足导致数据丢失
  - **HEALTH_METRICS**: 
    - 消息捕获率（实际捕获数 / 页面可见消息数）
    - 提取成功率（成功提取事件数 / 原始 turn 数）
    - 存储使用量（chrome.storage 占用）

- **NON_FUNCTIONAL_CONSTRAINTS**:
  - **RELIABILITY_REPEATABILITY**: 
    - MutationObserver 需稳定监听 DOM 变化
    - 提取结果应可重复（相同输入应产生相同输出，除非 LLM 非确定性）
    - 存储操作需原子性（避免并发写入冲突）
  - **OBSERVABILITY**: 
    - 控制台日志记录关键操作（捕获消息、提取触发、API 调用）
    - 面板显示当前状态（已捕获 turn 数、最后更新时间）
    - 错误信息需显式展示给用户
  - **EXTENSIBILITY**: 
    - 支持未来添加新的事件类型（fact/assumption/concept 等可扩展）
    - 支持未来添加关系提取（当前仅时间线，预留扩展点）
    - 支持未来多标签页同步（当前单标签页，架构允许扩展）

## [PART_2:SYSTEM_DESIGN]

- **ARCHITECTURE_OVERVIEW**: 
  - Chrome Extension (Manifest V3) 架构
  - Content Script 注入到 ChatGPT 页面，通过 MutationObserver 监听 DOM 变化
  - Background Service Worker（可选，当前 MVP 不需要）
  - Popup Panel 提供用户界面（Extract 按钮 + 时间线视图）
  - chrome.storage.local 存储原始对话和提取事件
  - 外部 API 调用（ChatGPT API 或其他 LLM API）进行事件提取

- **COMPONENTS**:
  - **COMPONENT_LIST**: 
    - manifest.json（扩展配置）
    - content.js（DOM 拦截与消息捕获）
    - panel.html（用户界面）
    - panel.js（提取逻辑与时间线渲染）
    - styles.css（样式）
  - **RESPONSIBILITIES**: 
    - **content.js**: 
      - 监听 DOM 变化（MutationObserver）
      - 提取 user/assistant 消息节点
      - 生成 turn 记录（conversation_id, turn_id, role, timestamp, raw_text）
      - 保存到 chrome.storage.local
    - **panel.js**: 
      - 读取 chrome.storage.local 中的原始 turns
      - 构建提取 prompt
      - 调用外部 API 进行事件提取
      - 保存提取结果
      - 渲染时间线视图
    - **panel.html**: 
      - 提供 Extract 按钮
      - 显示时间线输出区域
      - 显示状态信息（已捕获 turn 数等）
  - **INTERACTIONS**: 
    - Content Script → chrome.storage.local（写入原始 turns）
    - Panel → chrome.storage.local（读取原始 turns，写入提取事件）
    - Panel → External API（发送提取请求，接收 JSON 响应）
    - Panel → DOM（渲染时间线视图）

- **DATA_MODEL_STORAGE**:
  - **CORE_DATA**: 
    - **Raw Turns** (append-only):
      ```json
      {
        "conversation_id": "uuid",
        "turn_id": 12,
        "role": "user | assistant",
        "timestamp": "2025-01-01T12:00:00Z",
        "raw_text": "完整原文"
      }
      ```
    - **Timeline Events** (append-only):
      ```json
      {
        "event_id": "uuid",
        "turn_id": 12,
        "role": "user",
        "event_type": "assumption | fact | concept | constraint | question | claim | revision | unresolved",
        "text": "提取的文本片段",
        "status": "open"
      }
      ```
  - **MUTABILITY**: 
    - Raw Turns: append-only（不允许修改/删除）
    - Timeline Events: append-only（不允许修改，status 可更新但需记录历史）
  - **VERSIONING_TIMELINE_STATE**: 
    - conversation_id 标识一次完整对话
    - turn_id 标识对话轮次（递增）
    - timestamp 记录精确时间
    - 不需要显式版本号（append-only 天然支持时间线）

- **KEY_FLOWS**:
  - **END_TO_END_FLOW**: 
    1. 用户打开 ChatGPT 页面
    2. Content Script 注入，启动 MutationObserver
    3. 用户发送消息，ChatGPT 返回回复
    4. DOM 变化触发 observer，content.js 提取消息节点
    5. 生成 turn 记录，保存到 chrome.storage.local
    6. 用户点击扩展图标，打开 panel.html
    7. 用户点击 "Extract Timeline" 按钮
    8. panel.js 读取所有原始 turns
    9. 构建提取 prompt（包含所有 turns 的 raw_text）
    10. 调用外部 API（ChatGPT API 或其他）
    11. 接收 JSON 格式的提取结果
    12. 解析并保存为 Timeline Events
    13. 渲染时间线视图到 panel.html
  - **DETERMINISTIC_STEPS**: 
    - DOM 节点选择（基于 CSS 选择器，假设 ChatGPT UI 稳定）
    - Turn 记录生成（时间戳、role 判断）
    - 存储读写（chrome.storage API）
    - 时间线渲染（基于已有数据）
  - **NON_DETERMINISTIC_STEPS**: 
    - 事件提取（LLM API 调用，可能返回不同结果）
    - DOM 结构变化（ChatGPT UI 更新可能导致选择器失效）

- **FAILURE_RECOVERY**:
  - **FAILURE_POINTS**: 
    - DOM 选择器失效（ChatGPT UI 更新）
    - API 调用失败（网络错误、认证失败、非 JSON 响应）
    - 存储配额超限（chrome.storage.local 5MB 限制）
    - 提取结果解析失败（返回格式不符合预期）
  - **RETRY_REPLAY_SKIP**: 
    - DOM 选择器失效：提供 fallback 选择器，记录错误日志
    - API 调用失败：显示错误信息，允许用户重试
    - 存储超限：提示用户清理旧数据，或仅保留最近 N 个 turns
    - 解析失败：显示原始 API 响应，允许手动修复
  - **ANTI_SILENT_FAILURE**: 
    - 所有错误需在 panel 中显式显示
    - 控制台记录详细错误信息（包含堆栈）
    - 关键操作（保存 turn、提取事件）需有成功/失败反馈
    - 定期检查存储数据完整性（turn_id 连续性）

## [PART_3:IMPLEMENTATION_PLAN]

- **REPO_STRUCTURE**:
  - **DIRECTORY_TREE**: 
    ```
    sidecar/
    ├── manifest.json          # 扩展配置
    ├── content.js             # DOM 拦截逻辑
    ├── panel.html             # 用户界面
    ├── panel.js               # 提取与渲染逻辑
    └── styles.css             # 样式文件
    ```
  - **DIR_RESPONSIBILITIES**: 
    - sidecar/ 为扩展根目录，所有文件平铺（MVP 阶段）
  - **CORE_MODULE_LOCATIONS**: 
    - content.js: DOM 拦截与消息捕获
    - panel.js: 提取逻辑与时间线渲染

- **INTERFACE_STABILITY**:
  - **STABLE_INTERFACES**: 
    - chrome.storage.local 数据结构（Raw Turn / Timeline Event schema）
    - 提取 API 请求/响应格式（prompt 模板 + JSON 输出）
    - panel.js 与 content.js 的通信协议（通过 chrome.storage）
  - **CHANGEABLE_AREAS**: 
    - DOM 选择器（随 ChatGPT UI 变化需调整）
    - 提取 prompt 模板（可优化但需保持输出格式稳定）
    - UI 样式（styles.css 可自由调整）

- **MODULE_SPECS**:
  - **MODULES**: 
    - **content.js**:
      - **IO_CONTRACTS**: 
        - 输入：DOM 变化事件（MutationObserver callback）
        - 输出：写入 chrome.storage.local（key: `raw_turns_${conversation_id}`）
      - **SIDE_EFFECTS**: 
        - 读取 DOM（querySelector）
        - 写入 chrome.storage.local
        - 控制台日志输出
    - **panel.js**:
      - **IO_CONTRACTS**: 
        - 输入：用户点击 Extract 按钮
        - 输出：渲染时间线到 DOM，写入 chrome.storage.local（key: `timeline_events_${conversation_id}`）
      - **SIDE_EFFECTS**: 
        - 读取 chrome.storage.local
        - HTTP 请求（外部 API）
        - 写入 chrome.storage.local
        - DOM 操作（渲染时间线）
    - **panel.html**:
      - **IO_CONTRACTS**: 
        - 输入：用户交互（点击按钮）
        - 输出：显示时间线视图
      - **SIDE_EFFECTS**: 
        - DOM 渲染（静态 HTML + 动态内容）

- **MVP**:
  - **MVP_MUST_HAVE**: 
    - 基本的 DOM 拦截（MutationObserver）
    - 消息节点识别（user/assistant）
    - Raw turn 记录与存储
    - Extract 按钮与基本提取流程
    - 保守的提取 prompt（仅提取显式信息，8 种事件类型）
    - 简单的时间线视图（文本列表）
    - 错误处理（API 失败、解析失败）
  - **MVP_LATER**: 
    - 多标签页同步
    - 事件关系提取
    - 富媒体内容处理（代码块、图片）
    - 时间线过滤/搜索
    - 导出功能（JSON/CSV）
    - 可视化图表
  - **EVOLUTION_STRATEGY**: 
    - 保持数据模型向后兼容（append-only 天然支持）
    - 新功能通过新存储 key 实现（不破坏现有数据）
    - 提取 prompt 可逐步优化（但输出格式保持稳定）
    - UI 可逐步增强（但核心流程不变）

## [PART_4:HOW_TO_RUN]

- **RUN_COMMANDS**: 
  ```bash
  # 1. 进入扩展目录
  cd sidecar/
  
  # 2. 在 Chrome 中加载扩展
  # - 打开 chrome://extensions/
  # - 开启"开发者模式"
  # - 点击"加载已解压的扩展程序"
  # - 选择 sidecar/ 目录
  
  # 3. 打开 ChatGPT 页面
  # - 访问 https://chat.openai.com/
  # - 开始对话（扩展会自动捕获消息）
  
  # 4. 打开扩展面板
  # - 点击浏览器工具栏中的扩展图标
  # - 点击 "Extract Timeline" 按钮
  # - 查看时间线视图
  ```

- **INPUT_SOURCES**: 
  - ChatGPT 网页 DOM（通过 content.js 自动捕获）
  - 用户手动触发（点击 Extract 按钮）
  - 外部 API（提取服务，需配置 API key）

- **OUTPUT_ARTIFACTS**: 
  - chrome.storage.local 中的原始数据：
    - `raw_turns_${conversation_id}`: 原始对话 turns
    - `timeline_events_${conversation_id}`: 提取的事件
  - 面板中的时间线视图（HTML 渲染）

- **INTERMEDIATE_ARTIFACTS**: 
  - 控制台日志（content.js 和 panel.js 的 console.log）
  - 提取 prompt（可在 panel.js 中查看/调试）
  - API 响应（原始 JSON，用于调试解析问题）

- **ONE_SHOT_RUNNABILITY**: 
  - **依赖**: 
    - Chrome 浏览器（支持 Manifest V3）
    - 网络连接（访问 ChatGPT + 外部 API）
  - **环境变量**: 
    - API_KEY（外部 LLM API 的认证密钥，需在 panel.js 中配置）
  - **权限**: 
    - 扩展需有 storage、activeTab、scripting 权限
    - 需有 https://chat.openai.com/* 的 host_permissions

## [PART_5:HOW_TO_DEPLOY]

- **DEPLOYMENT_OPTIONS**: 
  - **本地开发模式**（推荐 MVP 阶段）:
    - 直接加载未打包的扩展目录
    - 便于调试和修改
    - 无需发布流程
  - **Chrome Web Store 发布**（未来）:
    - 打包为 .crx 文件
    - 提交审核
    - 适合正式使用场景
  - **企业策略部署**（可选）:
    - 通过 Chrome 企业策略强制安装
    - 适合团队内部使用

- **LONG_RUNNING_FIT**: 
  - Content Script 在页面加载时注入，页面关闭时卸载（适合事件驱动）
  - 不需要长期运行的 Background Service Worker（MVP 阶段）
  - 数据持久化在 chrome.storage.local（浏览器重启不丢失）

- **STATE_PERSISTENCE**: 
  - **存储位置**: chrome.storage.local（浏览器本地存储）
  - **存储内容**: 
    - Raw turns（按 conversation_id 组织）
    - Timeline events（按 conversation_id 组织）
  - **备份策略**: 
    - MVP 阶段：无自动备份（用户需手动导出）
    - 未来：支持导出为 JSON 文件，或同步到云端

- **TOOLCHAIN_INTEGRATION**: 
  - 当前：独立 Chrome 扩展，不依赖 CI/CD
  - 未来可集成：
    - 自动化测试（验证 DOM 选择器是否有效）
    - 数据导出脚本（批量处理存储数据）
    - API 服务化（提取逻辑可独立为微服务）

- **DOCKERFILE_NOTE**: 
  - Chrome 扩展不需要容器化部署（直接在浏览器中运行）
  - 如果未来提取逻辑独立为后端服务，可考虑容器化
  - 当前架构：客户端扩展 + 外部 API，无需 Docker

## [PART_6:VALIDATION_DEBUGGING]

- **VALIDATION**:
  - **SUCCESS_CHECKS**: 
    - 打开 ChatGPT 页面，发送一条消息，检查控制台是否有 "Captured turn" 日志
    - 打开扩展面板，检查是否显示 "Captured X turns"
    - 点击 Extract 按钮，检查是否显示时间线（格式：`[Turn N][event_type] text`）
    - 检查 chrome.storage.local 中是否有 `raw_turns_*` 和 `timeline_events_*` 数据
  - **REGRESSION_GUARDS**: 
    - DOM 选择器测试（定期验证 ChatGPT UI 是否变化）
    - 提取 prompt 输出格式验证（确保返回 JSON 数组）
    - 存储数据完整性检查（turn_id 连续性、必需字段存在）

- **DEBUGGING**:
  - **WHERE_TO_START**: 
    1. **消息未捕获**:
       - 检查 content.js 是否正确注入（控制台是否有初始化日志）
       - 检查 DOM 选择器是否有效（在控制台手动执行 querySelector）
       - 检查 MutationObserver 是否触发（添加详细日志）
    2. **提取失败**:
       - 检查 API key 是否配置正确
       - 检查网络请求是否成功（Network 面板）
       - 检查 API 响应格式（是否为有效 JSON）
       - 检查提取 prompt 构建是否正确（console.log 输出 prompt）
    3. **时间线不显示**:
       - 检查 panel.js 是否正确读取存储数据
       - 检查事件数据格式是否正确
       - 检查 DOM 渲染逻辑（检查 output 元素是否存在）
  - **REPLAY_DRYRUN_DEBUG_MODE**: 
    - **Replay**: 支持重新提取（读取已有 raw turns，重新调用 API）
    - **Dry-run**: 支持预览 prompt（不调用 API，仅显示构建的 prompt）
    - **Debug mode**: 控制台详细日志（可通过环境变量或配置开关）
  - **LOGGING_TRACING**: 
    - Content Script: 记录每个捕获的 turn（turn_id, role, timestamp）
    - Panel: 记录提取触发、API 调用、响应解析、渲染完成
    - 错误日志: 包含堆栈信息、上下文数据（conversation_id, turn_id 等）
    - 关键指标: 捕获消息数、提取事件数、API 调用耗时


