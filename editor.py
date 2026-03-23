import os
import subprocess
from config import TEMP_DIR, WATERMARK_POSITIONS, RESOLUTIONS
from utils import ensure_temp_dir, parse_time_to_seconds, get_file_size_mb


def run_ffmpeg(command: list) -> tuple:
    """Jalankan perintah FFmpeg dan return (success, output)"""
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=300  # 5 menit timeout
        )
        if result.returncode != 0:
            return False, result.stderr
        return True, result.stdout
    except subprocess.TimeoutExpired:
        return False, "Proses terlalu lama (timeout 5 menit)"
    except Exception as e:
        return False, str(e)


def cut_by_time(video_path: str, start_time: str, end_time: str, output_name: str = None) -> str:
    """
    Potong video berdasarkan waktu start dan end
    Return: path video hasil potongan
    """
    ensure_temp_dir()

    start_sec = parse_time_to_seconds(start_time)
    end_sec = parse_time_to_seconds(end_time)

    if end_sec <= start_sec:
        raise ValueError("Waktu akhir harus lebih besar dari waktu awal")

    duration = end_sec - start_sec

    if output_name is None:
        base = os.path.splitext(os.path.basename(video_path))[0]
        output_name = f"{base}_cut_{start_sec}_{end_sec}.mp4"

    output_path = os.path.join(TEMP_DIR, output_name)

    command = [
        'ffmpeg', '-y',
        '-ss', str(start_sec),
        '-i', video_path,
        '-t', str(duration),
        '-c', 'copy',
        '-avoid_negative_ts', 'make_zero',
        output_path
    ]

    success, msg = run_ffmpeg(command)
    if not success:
        # Fallback dengan re-encode jika copy gagal
        command = [
            'ffmpeg', '-y',
            '-ss', str(start_sec),
            '-i', video_path,
            '-t', str(duration),
            '-c:v', 'libx264',
            '-c:a', 'aac',
            '-preset', 'fast',
            output_path
        ]
        success, msg = run_ffmpeg(command)
        if not success:
            raise RuntimeError(f"Gagal memotong video: {msg}")

    return output_path


def cut_by_subtitle(video_path: str, subtitle_path: str) -> list:
    """
    Potong video otomatis berdasarkan segmen subtitle
    Return: list path video hasil potongan
    """
    ensure_temp_dir()

    # Parse file subtitle SRT
    segments = parse_srt(subtitle_path)
    if not segments:
        raise ValueError("Tidak ada segmen subtitle yang ditemukan")

    output_paths = []
    base = os.path.splitext(os.path.basename(video_path))[0]

    for i, (start, end, text) in enumerate(segments):
        output_name = f"{base}_sub_{i+1}.mp4"
        output_path = os.path.join(TEMP_DIR, output_name)
        duration = end - start

        command = [
            'ffmpeg', '-y',
            '-ss', str(start),
            '-i', video_path,
            '-t', str(duration),
            '-c', 'copy',
            output_path
        ]

        success, msg = run_ffmpeg(command)
        if success and os.path.exists(output_path):
            output_paths.append((output_path, text))

    return output_paths


def parse_srt(subtitle_path: str) -> list:
    """
    Parse file SRT menjadi list (start_sec, end_sec, text)
    """
    segments = []

    with open(subtitle_path, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()

    # Split per blok subtitle
    blocks = content.strip().split('\n\n')

    for block in blocks:
        lines = block.strip().split('\n')
        if len(lines) < 3:
            continue

        # Baris kedua adalah timestamp
        try:
            timestamp_line = lines[1]
            times = timestamp_line.split(' --> ')
            start = srt_time_to_seconds(times[0].strip())
            end = srt_time_to_seconds(times[1].strip())
            text = ' '.join(lines[2:]).strip()
            segments.append((start, end, text))
        except Exception:
            continue

    return segments


def srt_time_to_seconds(time_str: str) -> float:
    """Ubah format SRT time (HH:MM:SS,mmm) ke detik"""
    time_str = time_str.replace(',', '.')
    parts = time_str.split(':')
    hours = float(parts[0])
    minutes = float(parts[1])
    seconds = float(parts[2])
    return hours * 3600 + minutes * 60 + seconds


def add_watermark(video_path: str, watermark_text: str, position: str = "Kanan Bawah") -> str:
    """
    Tambah watermark teks ke video
    Return: path video dengan watermark
    """
    ensure_temp_dir()

    base = os.path.splitext(os.path.basename(video_path))[0]
    output_path = os.path.join(TEMP_DIR, f"{base}_watermark.mp4")

    pos = WATERMARK_POSITIONS.get(position, WATERMARK_POSITIONS["Kanan Bawah"])

    # Format posisi untuk drawtext
    pos_parts = pos.split(':')
    x_pos = pos_parts[0]
    y_pos = pos_parts[1]

    drawtext = (
        f"drawtext=text='{watermark_text}':"
        f"fontsize=24:"
        f"fontcolor=white:"
        f"borderw=2:"
        f"bordercolor=black:"
        f"x={x_pos}:y={y_pos}"
    )

    command = [
        'ffmpeg', '-y',
        '-i', video_path,
        '-vf', drawtext,
        '-c:v', 'libx264',
        '-c:a', 'copy',
        '-preset', 'fast',
        output_path
    ]

    success, msg = run_ffmpeg(command)
    if not success:
        raise RuntimeError(f"Gagal menambah watermark: {msg}")

    return output_path


def compress_video(video_path: str, target_size_mb: int = 45, resolution: str = "720p") -> str:
    """
    Kompres video agar ukurannya sesuai target
    Return: path video hasil kompresi
    """
    ensure_temp_dir()

    base = os.path.splitext(os.path.basename(video_path))[0]
    output_path = os.path.join(TEMP_DIR, f"{base}_compressed.mp4")

    res = RESOLUTIONS.get(resolution, RESOLUTIONS["720p"])
    width, height = res.split('x')

    # Hitung bitrate target
    current_size = get_file_size_mb(video_path)
    if current_size <= target_size_mb:
        # Sudah cukup kecil, hanya ubah resolusi
        crf = "23"
    else:
        crf = "28"

    command = [
        'ffmpeg', '-y',
        '-i', video_path,
        '-vf', f'scale={width}:{height}',
        '-c:v', 'libx264',
        '-crf', crf,
        '-preset', 'fast',
        '-c:a', 'aac',
        '-b:a', '128k',
        output_path
    ]

    success, msg = run_ffmpeg(command)
    if not success:
        raise RuntimeError(f"Gagal mengompres video: {msg}")

    return output_path


def convert_format(video_path: str, target_format: str = "mp4", vertical: bool = False) -> str:
    """
    Ubah format video dan/atau aspect ratio
    vertical=True untuk format 9:16 (Shorts/Reels/TikTok)
    Return: path video hasil konversi
    """
    ensure_temp_dir()

    base = os.path.splitext(os.path.basename(video_path))[0]
    output_path = os.path.join(TEMP_DIR, f"{base}_converted.{target_format}")

    if vertical:
        # Konversi ke 9:16 untuk Shorts
        vf = "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2"
    else:
        vf = "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2"

    command = [
        'ffmpeg', '-y',
        '-i', video_path,
        '-vf', vf,
        '-c:v', 'libx264',
        '-c:a', 'aac',
        '-preset', 'fast',
        output_path
    ]

    success, msg = run_ffmpeg(command)
    if not success:
        raise RuntimeError(f"Gagal mengonversi video: {msg}")

    return output_path


def get_video_duration(video_path: str) -> float:
    """Dapatkan durasi video dalam detik menggunakan FFprobe"""
    command = [
        'ffprobe', '-v', 'error',
        '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1',
        video_path
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True)
        return float(result.stdout.strip())
    except Exception:
        return 0.0


def get_video_resolution(video_path: str) -> tuple:
    """Dapatkan resolusi video (width, height)"""
    command = [
        'ffprobe', '-v', 'error',
        '-select_streams', 'v:0',
        '-show_entries', 'stream=width,height',
        '-of', 'csv=p=0',
        video_path
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True)
        width, height = result.stdout.strip().split(',')
        return int(width), int(height)
    except Exception:
        return 1280, 720