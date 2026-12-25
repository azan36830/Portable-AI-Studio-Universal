#!/usr/bin/env bash
set -e

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
LLM_DIR="$ROOT_DIR/app/llm-models"
IMG_DIR="$ROOT_DIR/app/models"
STT_DIR="$ROOT_DIR/app/speech-models"
mkdir -p "$LLM_DIR" "$IMG_DIR" "$STT_DIR"

echo "=========================================="
echo "  USB Model Downloader (PC & Android)"
echo "=========================================="
echo "1) Qwen2.5-1.5B-Instruct Q4_K_M (~1.0 GB — 4GB/6GB RAM phones)"
echo "2) Qwen2.5-7B-Instruct Q4_K_M (~4.7 GB — 8GB/12GB RAM phones & PC)"
echo "3) Muse Glimmer 1.5 30B Abliterated (Uncensored) Q4_K_M (~18 GB — 24GB RAM / PC)"
echo "4) Whisper base.en (~142 MB — Speech-to-Text)"
echo "5) DreamShaper 8 SD1.5 (~2.1 GB — Image Generation)"
echo "6) Custom URL (Paste any Hugging Face / GitHub .gguf or .safetensors direct link)"
echo ""
read -rp "Choose option (1-6): " CHOICE

download_file() {
  local url="$1"
  local dest="$2"
  echo "Downloading to $dest ..."
  if command -v curl >/dev/null 2>&1; then
    curl -L --progress-bar -o "$dest" "$url"
  elif command -v wget >/dev/null 2>&1; then
    wget -O "$dest" "$url"
  else
    echo "Please install curl or wget."
    exit 1
  fi
  echo "Saved: $dest"
}

case "$CHOICE" in
  1)
    download_file "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf" "$LLM_DIR/qwen2.5-1.5b-instruct-q4_k_m.gguf"
    ;;
  2)
    download_file "https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF/resolve/main/qwen2.5-7b-instruct-q4_k_m.gguf" "$LLM_DIR/qwen2.5-7b-instruct-q4_k_m.gguf"
    ;;
  3)
    download_file "https://huggingface.co/huihui-ai/Huihui-Muse-Glimmer-1.5-30B-abliterated-GGUF/resolve/main/Huihui-Muse-Glimmer-1.5-30B-abliterated.Q4_K_M.gguf" "$LLM_DIR/Huihui-Muse-Glimmer-1.5-30B-abliterated.Q4_K_M.gguf"
    ;;
  4)
    download_file "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin" "$STT_DIR/ggml-base.en.bin"
    ;;
  5)
    download_file "https://huggingface.co/Lykon/DreamShaper/resolve/main/DreamShaper_8_pruned.safetensors" "$IMG_DIR/DreamShaper_8_pruned.safetensors"
    ;;
  6)
    read -rp "Paste direct download URL: " CUSTOM_URL
    read -rp "Type (llm / image / whisper): " KIND
    FNAME="$(basename "${CUSTOM_URL%%\?*}")"
    if [ "$KIND" = "image" ]; then
      download_file "$CUSTOM_URL" "$IMG_DIR/$FNAME"
    elif [ "$KIND" = "whisper" ]; then
      download_file "$CUSTOM_URL" "$STT_DIR/$FNAME"
    else
      download_file "$CUSTOM_URL" "$LLM_DIR/$FNAME"
    fi
    ;;
  *)
    echo "Invalid option."
    exit 1
    ;;
esac
