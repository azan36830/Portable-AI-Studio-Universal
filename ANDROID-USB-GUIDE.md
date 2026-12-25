# Portable AI Studio — Laptop + Android (USB OTG) Guide

Ab yeh poori repo **Windows, Linux, macOS, aur Android (har RAM wale phone)** ke liye design ho chuki hai! Saare models USB drive par rehte hain — phone ki internal storage use nahi hoti.

## Phone RAM Ke Hisaab Se Models
- **4GB – 6GB RAM Phone:** 0.5B–3B Q4 GGUF LLMs, SD 1.5 (2GB), Whisper tiny/base
- **8GB – 12GB RAM Phone:** 7B–14B Q4 GGUF LLMs, SD 1.5 / SDXL, Whisper base/small
- **16GB – 24GB RAM Phone:** 30B Q4 GGUF (jaise **Muse Glimmer 1.5 Uncensored**), SDXL, Whisper, Kokoro TTS

---

## Step 1: Laptop/PC Par USB Tayyar Karein
1. Apni USB drive (64GB+ USB 3.0) ko **exFAT** format karein.
2. Poora `Portable-Local-Studio` folder USB mein copy karein.
3. Apne pasand ke models USB ke folders mein rakhein (ya UI ke **Model Manager** se download karein):
   - **LLM Models (.gguf):** `app/llm-models/`
   - **Image Models (.safetensors/.ckpt):** `app/models/`
   - **Whisper Models (.bin):** `app/speech-models/`
4. **Laptop/PC par chalane ke liye:** `windows.bat` (Windows), `./linux.sh` (Linux), ya `./mac.sh` (Mac).

---

## Step 2: Phone Par USB OTG Se Chalayein (Kisi Bhi RAM Wale Phone Par)
1. Phone mein **Termux** (F-Droid se) install karein.
2. USB drive ko **OTG cable/adapter** se phone mein lagayein.
3. Termux khol kar storage permission dein aur USB folder mein jayein:
   ```bash
   termux-setup-storage
   cd /storage/<YOUR-USB-ID>/Portable-Local-Studio
   ```
4. Bas yeh ek command chalayein (pehle run par ARM64 backends USB mein build ho jayenge, us ke baad har baar direct start hoga):
   ```bash
   bash android.sh
   ```
5. Phone ke browser (Chrome) mein kholein: **`http://localhost:1420`**

*(Bonus: Agar aap ko autonomous coding/file agent chahiye toh `android-usb/run-on-phone.sh` chala kar `http://localhost:7860` par **Glimmer Agent Web UI** bhi use kar sakte hain.)*
