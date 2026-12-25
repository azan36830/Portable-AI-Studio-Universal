#!/data/data/com.termux/files/usr/bin/bash
set -e

echo "=== Glimmer 1.5 Android (Termux) Setup ==="
pkg update -y
pkg install -y python git cmake clang ninja wget

# Install Python dependencies for Glimmer Agent Web UI
pip install --upgrade pip
pip install -r "$(dirname "$0")/agent/requirements.txt"

# Build llama.cpp (ARM64) in Termux home if not already built
LLAMA_DIR="$HOME/llama.cpp"
if [ ! -f "$LLAMA_DIR/build/bin/llama-server" ]; then
  echo "Cloning and building llama.cpp for Android ARM64..."
  rm -rf "$LLAMA_DIR"
  git clone --depth 1 https://github.com/ggml-org/llama.cpp.git "$LLAMA_DIR"
  cmake -S "$LLAMA_DIR" -B "$LLAMA_DIR/build" -G Ninja -DBUILD_SHARED_LIBS=OFF -DLLAMA_CURL=OFF
  cmake --build "$LLAMA_DIR/build" --target llama-server -j$(nproc)
fi

echo ""
echo "Setup complete! Ab run-on-phone.sh chalayein:"
echo "  bash run-on-phone.sh"
