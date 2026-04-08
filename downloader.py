import os
import yt_dlp
from config import TEMP_DIR
from utils import ensure_temp_dir


async def download_youtube(url: str, quality: str = "720p") -> tuple:
    """
    Download video dari YouTube
    Coba yt-dlp dulu, fallback ke pytubefix jika gagal
    Return: (video_path, info_dict)
    """
    ensure_temp_dir()

    # Coba yt-dlp dulu
    try:
        return await _download_ytdlp(url)
    except Exception as e:
        print(f"yt-dlp gagal: {e}, mencoba pytubefix...")

    # Fallback ke pytubefix
    try:
        return await _download_pytubefix(url)
    except Exception as e2:
        raise RuntimeError(f"Semua metode download gagal. Error: {e2}")


async def _download_ytdlp(url: str) -> tuple:
    """Download menggunakan yt-dlp"""
    ydl_opts = {
        'format': 'bestvideo[ext=mp4][height<=720]+bestaudio[ext=m4a]/best[ext=mp4]/best',
        'outtmpl': f'{TEMP_DIR}/%(id)s.%(ext)s',
        'quiet': True,
        'no_warnings': True,
        'merge_output_format': 'mp4',
        'extractor_args': {
            'youtube': {
                'player_client': ['android_vr', 'web_creator'],
            }
        },
        'http_headers': {
            'User-Agent': 'com.google.android.youtube/17.36.4 (Linux; U; Android 12; GB) gzip',
        },
        'socket_timeout': 30,
        'retries': 3,
        'postprocessors': [{
            'key': 'FFmpegVideoConvertor',
            'preferedformat': 'mp4',
        }],
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        video_id = info['id']
        video_path = f"{TEMP_DIR}/{video_id}.mp4"

        if not os.path.exists(video_path):
            for ext in ['mkv', 'webm', 'avi']:
                alt_path = f"{TEMP_DIR}/{video_id}.{ext}"
                if os.path.exists(alt_path):
                    video_path = alt_path
                    break

        if not os.path.exists(video_path):
            raise FileNotFoundError("File video tidak ditemukan setelah download")

        return video_path, info


async def _download_pytubefix(url: str) -> tuple:
    """Download menggunakan pytubefix sebagai fallback"""
    from pytubefix import YouTube
    from pytubefix.cli import on_progress

    yt = YouTube(url, on_progress_callback=on_progress, use_oauth=False, allow_oauth_cache=False)

    # Ambil stream terbaik
    stream = yt.streams.filter(
        progressive=True,
        file_extension='mp4'
    ).order_by('resolution').desc().first()

    if not stream:
        stream = yt.streams.get_highest_resolution()

    if not stream:
        raise RuntimeError("Tidak ada stream yang tersedia")

    # Download
    output_path = stream.download(output_path=TEMP_DIR)

    # Buat info dict menyerupai yt-dlp
    info = {
        'id': yt.video_id,
        'title': yt.title,
        'duration': yt.length,
        'thumbnail': yt.thumbnail_url,
        'uploader': yt.author,
        'view_count': yt.views,
        'description': yt.description or '',
        'subtitles': {},
        'automatic_captions': {},
    }

    # Rename file ke format standar
    standard_path = f"{TEMP_DIR}/{yt.video_id}.mp4"
    if output_path != standard_path:
        os.rename(output_path, standard_path)

    return standard_path, info


async def get_video_info(url: str) -> dict:
    """Ambil informasi video tanpa mendownload"""
    try:
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'skip_download': True,
            'extractor_args': {
                'youtube': {
                    'player_client': ['android_vr', 'web_creator'],
                }
            },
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
    except Exception:
        from pytubefix import YouTube
        yt = YouTube(url)
        return {
            'title': yt.title,
            'duration': yt.length,
            'thumbnail': yt.thumbnail_url,
            'uploader': yt.author,
            'view_count': yt.views,
            'description': yt.description or '',
            'subtitles': {},
            'automatic_captions': {},
        }


async def download_subtitles(url: str, lang: str = 'id') -> str:
    """Download subtitle video YouTube"""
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
        'extractor_args': {
            'youtube': {
                'player_client': ['android_vr', 'web_creator'],
            }
        },
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            video_id = info['id']

            for l in [lang, 'en']:
                for ext in ['srt', 'vtt']:
                    path = f"{TEMP_DIR}/{video_id}.{l}.{ext}"
                    if os.path.exists(path):
                        return path
    except Exception as e:
        print(f"Download subtitle gagal: {e}")

    return None