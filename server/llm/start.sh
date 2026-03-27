#!/usr/bin/env bash
set -e

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

MODEL="qwen7b-work"
LOG_DIR="$SCRIPT_DIR/logs"
TMP_DIR="$SCRIPT_DIR/tmp"
PROMPT_DIR="$SCRIPT_DIR/prompt"

mkdir -p "$LOG_DIR" "$TMP_DIR"

echo "🧠 Local LLM ready: $MODEL"
echo "----------------------------------"
echo "Mode:"
echo "  1) extract   → 结构化 / timeline"
echo "  2) validate  → 校验 / diff"
echo "  3) rewrite   → 重写 / 压缩"
echo "  4) summary   → 对话总结 / bullet points"
echo "----------------------------------"

read -p "Select mode (1/2/3/4): " MODE

case $MODE in
  1) PROMPT="extract.txt";;
  2) PROMPT="validate.txt";;
  3) PROMPT="rewrite.txt";;
  4) PROMPT="summary.txt";;
  *) echo "Invalid mode"; exit 1;;
esac

echo "Enter input (Ctrl+D to finish):"
INPUT=$(cat)

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
OUT="$TMP_DIR/output_$TIMESTAMP.json"

# Combine prompt template with input
PROMPT_FILE="$PROMPT_DIR/$PROMPT"
if [ ! -f "$PROMPT_FILE" ]; then
  echo "Error: Prompt file $PROMPT_FILE not found"
  exit 1
fi

# Read prompt template and append input
FULL_PROMPT=$(cat "$PROMPT_FILE")
FULL_PROMPT="$FULL_PROMPT$INPUT"

echo "$FULL_PROMPT" | ollama run "$MODEL" | tee "$OUT"

echo ""
echo "✅ Output saved to $OUT"
