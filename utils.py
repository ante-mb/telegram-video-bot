import os
import shutil
import re
from config import TEMP_DIR


def ensure_temp_dir():
    """Buat folder temp jika belum ada"""
    if not os.path.exists(TEMP_DIR):
        os.makedirs(TEMP_DIR)


def cleanup_files(*file_paths):
    """Hapus file sementara setelah selesai diproses"""
    for path in file_paths:
        try:
            if path and os.path.exists(path):
                os.remove(path)
        except Exception as e:
            print(f"Gagal hapus file {path}: {e}")


def cleanup_folder(folder_path):
    """Hapus seluruh folder sementara"""
    try:
        if os.path.exists(folder_path):
            shutil.rmtree(folder_path)
    except Exception as e:
        print(f"Gagal hapus folder {folder_path}: {e}")


def format_duration(seconds):
    """Ubah detik menjadi format HH:MM:SS"""
    if not seconds:
        return "00:00:00"
    seconds = int(seconds)
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def parse_time_to_seconds(time_str):
    """
    Ubah format waktu ke detik
    Format yang didukung: HH:MM:SS, MM:SS, atau angka detik langsung
    """
    time_str = time_str.strip()

    # Format angka langsung (detik)
    if re.match(r'^\d+$', time_str):
        return int(time_str)

    # Format MM:SS
    if re.match(r'^\d{1,2}:\d{2}$', time_str):
        parts = time_str.split(':')
        return int(parts[0]) * 60 + int(parts[1])

    # Format HH:MM:SS
    if re.match(r'^\d{1,2}:\d{2}:\d{2}$', time_str):
        parts = time_str.split(':')
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])

    raise ValueError(f"Format waktu tidak valid: {time_str}. Gunakan HH:MM:SS atau MM:SS")


def seconds_to_timestamp(seconds):
    """Ubah detik ke format timestamp HH:MM:SS"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def get_file_size_mb(file_path):
    """Dapatkan ukuran file dalam MB"""
    if os.path.exists(file_path):
        size_bytes = os.path.getsize(file_path)
        return round(size_bytes / (1024 * 1024), 2)
    return 0


def sanitize_filename(filename):
    """Bersihkan nama file dari karakter yang tidak valid"""
    filename = re.sub(r'[<>:"/\\|?*]', '', filename)
    filename = filename.strip()
    filename = filename[:100]  # Batasi panjang nama file
    return filename


def progress_bar(current, total, length=10):
    """Buat progress bar teks sederhana"""
    if total == 0:
        return "░" * length
    filled = int(length * current / total)
    bar = "█" * filled + "░" * (length - filled)
    percent = round(100 * current / total)
    return f"{bar} {percent}%"