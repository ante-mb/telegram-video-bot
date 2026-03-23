import os
import yt_dlp
from config import TEMP_DIR
from utils import ensure_temp_dir, sanitize_filename


async def download_youtube(url: str, quality: str = "720p") -> tuple:
    """
    Download video dari YouTube
    Return: (video_path, info_dict)
    """
    ensure_temp_dir()

    ydl_opts = {
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
        'outtmpl': f'{TEMP_DIR}/%(id)s.%(ext)s',
        'quiet': True,
        'no_warnings': True,
        'merge_output_format': 'mp4',
        'postprocessors': [{
            'key': 'FFmpegVideoConvertor',
            'preferedformat': 'mp4',
        }],
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        video_id = info['id']
        video_path = f"{TEMP_DIR}/{video_id}.mp4"

        # Cek apakah file berhasil didownload
        if not os.path.exists(video_path):
            # Coba cari file dengan ekstensi lain
            for ext in ['mkv', 'webm', 'avi']:
                alt_path = f"{TEMP_DIR}/{video_id}.{ext}"
                if os.path.exists(alt_path):
                    video_path = alt_path
                    break

        if not os.path.exists(video_path):
            raise FileNotFoundError(f"File video tidak ditemukan setelah download: {video_path}")

        return video_path, info


async def get_video_info(url: str) -> dict:
    """
    Ambil informasi video tanpa mendownload
    Return: info_dict
    """
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)
        return {
            'title': info.get('title', 'Unknown'),
            'duration': info.get('duration', 0),
            'thumbnail': info.get('thumbnail', ''),
            'uploader': info.get('uploader', 'Unknown'),
            'view_count': info.get('view_count', 0),
            'description': info.get('description', ''),
            'subtitles': info.get('subtitles', {}),
            'automatic_captions': info.get('automatic_captions', {}),
        }


async def download_subtitles(url: str, lang: str = 'id') -> str:
    """
    Download subtitle video YouTube
    Return: path file subtitle (.srt)
    """
    ensure_temp_dir()

    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitleslangs': [lang, 'en'],
        'subtitlesformat': 'srt',
        'outtmpl': f'{TEMP_DIR}/%(id)s',
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        video_id = info['id']

        # Cari file subtitle
        for l in [lang, 'en']:
            srt_path = f"{TEMP_DIR}/{video_id}.{l}.srt"
            if os.path.exists(srt_path):
                return srt_path

        # Coba format lain
        for l in [lang, 'en']:
            vtt_path = f"{TEMP_DIR}/{video_id}.{l}.vtt"
            if os.path.exists(vtt_path):
                return vtt_path

        return None