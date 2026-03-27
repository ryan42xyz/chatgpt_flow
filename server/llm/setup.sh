#!/usr/bin/env bash
set -e

echo "🚀 Setting up Ollama Local LLM System"
echo "======================================"

# Check if Ollama is installed
if ! command -v ollama &> /dev/null; then
    echo "❌ Ollama is not installed. Installing..."
    brew install ollama
else
    echo "✅ Ollama is already installed"
fi

# Start Ollama service
echo "📦 Starting Ollama service..."
brew services start ollama 2>/dev/null || ollama serve &
sleep 3

# Pull models
echo "📥 Pulling models (this may take a while)..."
echo "  - qwen2.5:7b-instruct (main model)"
ollama pull qwen2.5:7b-instruct || echo "⚠️  Failed to pull qwen2.5:7b-instruct, you may need to retry later"

echo "  - llama3:8b-instruct (backup model)"
ollama pull llama3:8b-instruct || echo "⚠️  Failed to pull llama3:8b-instruct, you may need to retry later"

echo "  - nomic-embed-text (embedding model)"
ollama pull nomic-embed-text || echo "⚠️  Failed to pull nomic-embed-text, you may need to retry later"

# Create custom model
echo "🔧 Creating custom qwen7b-work model..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODELLFILE="$SCRIPT_DIR/.ollama/modelfiles/qwen7b-work.modelfile"
if [ -f "$MODELLFILE" ]; then
    ollama create qwen7b-work -f "$MODELLFILE"
    echo "✅ Custom model 'qwen7b-work' created"
else
    echo "❌ Modelfile not found at $MODELLFILE"
    # Try fallback to home directory
    if [ -f "$HOME/.ollama/modelfiles/qwen7b-work.modelfile" ]; then
        echo "   Trying fallback location: $HOME/.ollama/modelfiles/qwen7b-work.modelfile"
        ollama create qwen7b-work -f "$HOME/.ollama/modelfiles/qwen7b-work.modelfile"
        echo "✅ Custom model 'qwen7b-work' created"
    else
        exit 1
    fi
fi

# Verify installation
echo ""
echo "🔍 Verifying installation..."
ollama list

echo ""
echo "✅ Setup complete!"
echo ""
echo "You can now use the system with:"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "  $SCRIPT_DIR/start.sh"

