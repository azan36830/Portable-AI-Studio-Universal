#!/data/data/com.termux/files/usr/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
MODELS_DIR="$REPO_ROOT/app/llm-models"
LLAMA_BIN="$HOME/llama.cpp/build/bin/llama-server"

if [ ! -f "$LLAMA_BIN" ]; then
  echo "llama-server not found. Pehle 'bash setup-termux.sh' chalayein."
  exit 1
fi

# Find first .gguf file in app/llm-models/ on the USB drive
MODEL_PATH=$(find "$MODELS_DIR" -maxdepth 2 -type f -name "*.gguf" | head -n 1)

if [ -z "$MODEL_PATH" ]; then
  echo "ERROR: Koi .gguf model file '$MODELS_DIR' mein nahi mili!"
  echo "Apna Muse-Glimmer-1.5-30B...gguf model USB ke 'app/llm-models/' folder mein rakhein."
  exit 1
fi

echo "Found model on USB: $MODEL_PATH"
echo "Starting llama-server on port 8080..."

"$LLAMA_BIN" -m "$MODEL_PATH" --host 127.0.0.1 --port 8080 -c 8192 -t 6 &
LLAMA_PID=$!

trap "kill $LLAMA_PID 2>/dev/null || true" EXIT

# Configure Glimmer Agent to use local llama-server (8080)
cat > "$SCRIPT_DIR/agent/config.json" <<EOF
{
  "base_url": "http://127.0.0.1:8080/v1",
  "api_key": "no-key",
  "model": "$(basename "$MODEL_PATH")",
  "reasoning_effort": "high",
  "temperature": 0.6,
  "max_tokens": 4096,
  "max_steps": 15,
  "enable_tools": true
}
EOF

echo ""
echo "Starting Glimmer Agent Web UI..."
echo "Phone ke browser (Chrome) mein kholein: http://localhost:7860"
echo ""
cd "$SCRIPT_DIR/agent"
python app.py
