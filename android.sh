#!/data/data/com.termux/files/usr/bin/bash
set -e

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR"

echo "=================================================="
echo "  Portable AI Studio — Android USB OTG Edition"
echo "=================================================="

# 1. Detect Phone RAM for adaptive guidance
TOTAL_KB=$(awk '/MemTotal/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)
TOTAL_GB=$(( TOTAL_KB / 1024 / 1024 ))
echo "Detected Device RAM: ~${TOTAL_GB} GB"

if [ "$TOTAL_GB" -le 6 ]; then
  echo "RAM Tier: Low (<=6GB) — Recommended: 0.5B-3B Q4 GGUF, SD 1.5 (2GB), Whisper tiny/base"
  export UV_THREADPOOL_SIZE=2
elif [ "$TOTAL_GB" -le 12 ]; then
  echo "RAM Tier: Medium (8-12GB) — Recommended: 7B-14B Q4 GGUF, SD 1.5 / SDXL, Whisper base/small"
  export UV_THREADPOOL_SIZE=4
else
  echo "RAM Tier: High (16-24GB+) — Capable of 30B Q4 GGUF (e.g. Muse Glimmer 1.5), SDXL, Whisper, Kokoro TTS!"
  export UV_THREADPOOL_SIZE=6
fi

# 2. Ensure Termux dependencies
if ! command -v node >/dev/null 2>&1 || ! command -v cmake >/dev/null 2>&1; then
  echo "Installing Termux packages (nodejs, git, cmake, clang, ninja)..."
  pkg update -y
  pkg install -y nodejs-lts git cmake clang ninja python
fi

# 3. Build portable ARM64 backends onto the USB drive if not present
BUILD_WORK="${HOME}/.cache/portable-ai-build"
mkdir -p "$BUILD_WORK" \
  "$ROOT_DIR/app/llm-backend/android/cpu" \
  "$ROOT_DIR/app/backend/android/cpu" \
  "$ROOT_DIR/app/speech-backend/linux/cpu"

if [ ! -f "$ROOT_DIR/app/llm-backend/android/cpu/llama-server" ]; then
  echo "[1/3] Building llama-server (ARM64) for LLM Chat..."
  rm -rf "$BUILD_WORK/llama.cpp"
  git clone --depth 1 https://github.com/ggml-org/llama.cpp.git "$BUILD_WORK/llama.cpp"
  cmake -S "$BUILD_WORK/llama.cpp" -B "$BUILD_WORK/llama.cpp/build" -G Ninja -DBUILD_SHARED_LIBS=OFF -DLLAMA_CURL=OFF
  cmake --build "$BUILD_WORK/llama.cpp/build" --target llama-server -j"$(nproc)"
  cp "$BUILD_WORK/llama.cpp/build/bin/llama-server" "$ROOT_DIR/app/llm-backend/android/cpu/llama-server"
  chmod +x "$ROOT_DIR/app/llm-backend/android/cpu/llama-server"
fi

if [ ! -f "$ROOT_DIR/app/backend/android/cpu/sd-server-cpu" ]; then
  echo "[2/3] Building sd-server (ARM64) for Image Generation..."
  rm -rf "$BUILD_WORK/stable-diffusion.cpp"
  git clone --depth 1 https://github.com/leejet/stable-diffusion.cpp.git "$BUILD_WORK/stable-diffusion.cpp"
  cmake -S "$BUILD_WORK/stable-diffusion.cpp" -B "$BUILD_WORK/stable-diffusion.cpp/build" -G Ninja -DBUILD_SHARED_LIBS=OFF
  cmake --build "$BUILD_WORK/stable-diffusion.cpp/build" -j"$(nproc)"
  if [ -f "$BUILD_WORK/stable-diffusion.cpp/build/bin/sd-server" ]; then
    cp "$BUILD_WORK/stable-diffusion.cpp/build/bin/sd-server" "$ROOT_DIR/app/backend/android/cpu/sd-server-cpu"
  elif [ -f "$BUILD_WORK/stable-diffusion.cpp/build/bin/sd" ]; then
    cp "$BUILD_WORK/stable-diffusion.cpp/build/bin/sd" "$ROOT_DIR/app/backend/android/cpu/sd-server-cpu"
  fi
  chmod +x "$ROOT_DIR/app/backend/android/cpu/sd-server-cpu" || true
fi

if [ ! -f "$ROOT_DIR/app/speech-backend/linux/cpu/whisper-cli" ]; then
  echo "[3/3] Building whisper-cli (ARM64) for Speech-to-Text..."
  rm -rf "$BUILD_WORK/whisper.cpp"
  git clone --depth 1 https://github.com/ggml-org/whisper.cpp.git "$BUILD_WORK/whisper.cpp"
  cmake -S "$BUILD_WORK/whisper.cpp" -B "$BUILD_WORK/whisper.cpp/build" -G Ninja -DBUILD_SHARED_LIBS=OFF
  cmake --build "$BUILD_WORK/whisper.cpp/build" --target whisper-cli -j"$(nproc)"
  cp "$BUILD_WORK/whisper.cpp/build/bin/whisper-cli" "$ROOT_DIR/app/speech-backend/linux/cpu/whisper-cli"
  chmod +x "$ROOT_DIR/app/speech-backend/linux/cpu/whisper-cli"
fi

# 4. Build frontend if app/dist is missing
if [ ! -d "$ROOT_DIR/app/dist" ] && [ -f "$ROOT_DIR/app/frontend/package.json" ]; then
  echo "Building Web UI frontend..."
  (cd "$ROOT_DIR/app/frontend" && npm install --no-audit --no-fund && npm run build)
fi

echo ""
echo "Starting Portable AI Studio on Android..."
echo "Open in phone browser: http://localhost:1420"
echo ""
export UAIS_HOST="${UAIS_HOST:-127.0.0.1}"
node "$ROOT_DIR/scripts/server/serve.cjs"
