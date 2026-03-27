# 本地 LLM 工作系统

这是一个基于 Ollama 的本地大语言模型工作系统，专为 M4 Pro (24GB) 优化。

## 📋 系统组件

### 已安装
- ✅ Ollama 服务
- ✅ 目录结构 (当前工作目录)
- ✅ 启动脚本 (`start.sh`)
- ✅ Prompt 模板 (extract, validate, rewrite)
- ✅ 自定义模型配置 (qwen7b-work)

### 需要下载的模型

由于模型文件较大（约 4-5GB），需要手动下载：

```bash
# 主模型（必选）
ollama pull qwen2.5:7b-instruct

# 创建自定义工作模型（使用当前目录的 Modelfile）
ollama create qwen7b-work -f ./.ollama/modelfiles/qwen7b-work.modelfile

# 备用模型（可选）
ollama pull llama3:8b-instruct
ollama pull nomic-embed-text
```

或者运行自动化安装脚本：
```bash
~/ai-work/setup.sh
```

## 🚀 使用方法

### 启动系统

```bash
~/ai-work/start.sh
```

然后选择模式：
1. **extract** - 结构化提取信息，输出 JSON
2. **validate** - 校验输入，查找矛盾和信息缺失
3. **rewrite** - 重写文本，使其更清晰和结构化

### 验证安装

```bash
~/ai-work/verify.sh
```

## 📁 目录结构

```
当前工作目录/
├── start.sh          # 主启动脚本
├── setup.sh          # 安装脚本
├── verify.sh         # 验证脚本
├── README.md         # 使用文档
├── prompt/           # Prompt 模板
│   ├── extract.txt
│   ├── validate.txt
│   └── rewrite.txt
├── .ollama/          # Ollama 配置
│   └── modelfiles/
│       └── qwen7b-work.modelfile
├── logs/             # 日志目录
└── tmp/              # 临时输出目录
```

## 🔧 模型配置

自定义模型 `qwen7b-work` 配置：
- **temperature**: 0 (确定性输出)
- **top_p**: 1
- **repeat_penalty**: 1.1
- **context size**: 8192
- **System prompt**: 专注于确定性、结构化输出，减少猜测和幻觉

## 💡 使用示例

1. **提取信息**：
   ```bash
   echo "会议记录：今天讨论了项目进度..." | ~/ai-work/start.sh
   # 选择模式 1
   ```

2. **验证内容**：
   ```bash
   cat document.txt | ~/ai-work/start.sh
   # 选择模式 2
   ```

3. **重写文本**：
   ```bash
   echo "需要重写的文本..." | ~/ai-work/start.sh
   # 选择模式 3
   ```

## ⚠️ 注意事项

- 模型下载可能需要较长时间，取决于网络速度
- 首次运行需要等待模型加载（约 10-30 秒）
- 确保有足够的磁盘空间（每个模型约 4-5GB）
- Ollama 服务需要保持运行：`brew services start ollama`

## 🔍 故障排除

如果遇到问题：

1. 检查 Ollama 服务状态：
   ```bash
   brew services list | grep ollama
   ```

2. 查看已安装的模型：
   ```bash
   ollama list
   ```

3. 测试模型是否工作：
   ```bash
   ollama run qwen7b-work "Hello"
   ```

4. 重新运行验证脚本：
   ```bash
   ~/ai-work/verify.sh
   ```

