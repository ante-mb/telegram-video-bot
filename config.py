import os

# Token Telegram Bot (diambil dari environment variable Railway)
BOT_TOKEN = os.getenv("BOT_TOKEN", "")

# API Key Anthropic untuk AI Scoring
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# Folder sementara untuk simpan video
TEMP_DIR = "temp"

# Ukuran maksimal file Telegram (50MB dalam bytes)
MAX_FILE_SIZE = 50 * 1024 * 1024

# Resolusi yang tersedia
RESOLUTIONS = {
    "360p": "640x360",
    "480p": "854x480",
    "720p": "1280x720",
    "1080p": "1920x1080",
}

# Format video yang didukung
SUPPORTED_FORMATS = ["mp4", "mkv", "avi", "mov", "webm"]

# Posisi watermark
WATERMARK_POSITIONS = {
    "Kiri Atas": "10:10",
    "Kanan Atas": "main_w-overlay_w-10:10",
    "Kiri Bawah": "10:main_h-overlay_h-10",
    "Kanan Bawah": "main_w-overlay_w-10:main_h-overlay_h-10",
    "Tengah": "main_w/2-overlay_w/2:main_h/2-overlay_h/2",
}

# Model Anthropic
ANTHROPIC_MODEL = "claude-sonnet-4-20250514"