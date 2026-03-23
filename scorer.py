import anthropic
from config import ANTHROPIC_API_KEY, ANTHROPIC_MODEL
from editor import get_video_duration, get_video_resolution
from utils import get_file_size_mb, progress_bar


def analyze_clip(video_path: str, title: str = "", index: int = 1) -> dict:
    """
    Analisa clip video dan beri skor
    Return: dict berisi skor dan analisa
    """
    # Ambil info teknis video
    duration = get_video_duration(video_path)
    width, height = get_video_resolution(video_path)
    file_size = get_file_size_mb(video_path)
    is_vertical = height > width

    # Hitung skor teknis
    scores = calculate_technical_scores(duration, width, height, file_size)

    # Dapatkan analisa AI
    ai_analysis = get_ai_analysis(
        duration=duration,
        width=width,
        height=height,
        file_size=file_size,
        title=title,
        is_vertical=is_vertical
    )

    # Hitung skor keseluruhan
    overall_score = calculate_overall_score(scores)

    # Tentukan platform terbaik
    best_platforms = get_best_platforms(duration, is_vertical, scores)

    # Tentukan label rekomendasi
    recommendation = get_recommendation_label(overall_score)

    return {
        'index': index,
        'title': title,
        'duration': duration,
        'resolution': f"{width}x{height}",
        'file_size': file_size,
        'is_vertical': is_vertical,
        'scores': scores,
        'overall_score': overall_score,
        'recommendation': recommendation,
        'best_platforms': best_platforms,
        'ai_analysis': ai_analysis,
    }


def calculate_technical_scores(duration: float, width: int, height: int, file_size: float) -> dict:
    """
    Hitung skor berdasarkan faktor teknis
    Return: dict skor per kategori (0-100)
    """
    scores = {}

    # 1. Skor Durasi
    if 15 <= duration <= 60:
        scores['duration'] = 95  # Ideal untuk Shorts
    elif 60 < duration <= 180:
        scores['duration'] = 80  # Bagus untuk YouTube
    elif duration < 15:
        scores['duration'] = 50  # Terlalu pendek
    elif 180 < duration <= 600:
        scores['duration'] = 65  # Agak panjang
    else:
        scores['duration'] = 40  # Terlalu panjang untuk clip

    # 2. Skor Resolusi
    pixels = width * height
    if pixels >= 1920 * 1080:
        scores['resolution'] = 100  # Full HD
    elif pixels >= 1280 * 720:
        scores['resolution'] = 85   # HD
    elif pixels >= 854 * 480:
        scores['resolution'] = 65   # SD
    else:
        scores['resolution'] = 40   # Low quality

    # 3. Skor Aspect Ratio
    is_vertical = height > width
    ratio = height / width if is_vertical else width / height

    if is_vertical and abs(ratio - 16/9) < 0.1:
        scores['aspect_ratio'] = 100  # Perfect 9:16
    elif not is_vertical and abs(ratio - 16/9) < 0.1:
        scores['aspect_ratio'] = 90   # Perfect 16:9
    elif is_vertical:
        scores['aspect_ratio'] = 75   # Vertikal tapi tidak sempurna
    else:
        scores['aspect_ratio'] = 70   # Horizontal tapi tidak sempurna

    # 4. Skor Ukuran File
    if file_size <= 10:
        scores['file_size'] = 95   # Ringan, mudah diupload
    elif file_size <= 25:
        scores['file_size'] = 85   # Masih oke
    elif file_size <= 45:
        scores['file_size'] = 70   # Agak besar
    else:
        scores['file_size'] = 40   # Terlalu besar

    # 5. Skor Potensi Viral (kombinasi durasi + resolusi)
    viral_base = (scores['duration'] * 0.6) + (scores['resolution'] * 0.4)
    if is_vertical:
        viral_base *= 1.1  # Bonus vertikal lebih viral di sosmed
    scores['viral'] = min(100, int(viral_base))

    # 6. Skor Retensi (berdasarkan durasi ideal)
    if 30 <= duration <= 90:
        scores['retention'] = 90
    elif 15 <= duration < 30:
        scores['retention'] = 80
    elif 90 < duration <= 180:
        scores['retention'] = 75
    else:
        scores['retention'] = 55

    return scores


def calculate_overall_score(scores: dict) -> int:
    """Hitung skor keseluruhan dari semua kategori"""
    weights = {
        'duration': 0.25,
        'resolution': 0.20,
        'aspect_ratio': 0.15,
        'file_size': 0.10,
        'viral': 0.20,
        'retention': 0.10,
    }
    total = sum(scores.get(k, 0) * w for k, w in weights.items())
    return min(100, int(total))


def get_best_platforms(duration: float, is_vertical: bool, scores: dict) -> list:
    """Tentukan platform terbaik untuk clip ini"""
    platforms = []

    if is_vertical:
        if duration <= 60:
            platforms.extend(['YouTube Shorts', 'TikTok', 'Instagram Reels'])
        elif duration <= 180:
            platforms.extend(['TikTok', 'Instagram Reels'])
        else:
            platforms.append('Instagram TV')
    else:
        if duration <= 60:
            platforms.extend(['YouTube', 'Facebook'])
        elif duration <= 600:
            platforms.extend(['YouTube', 'Facebook', 'LinkedIn'])
        else:
            platforms.append('YouTube')

    return platforms


def get_recommendation_label(score: int) -> str:
    """Beri label rekomendasi berdasarkan skor"""
    if score >= 85:
        return "🏆 SANGAT DIREKOMENDASIKAN"
    elif score >= 70:
        return "🥈 DIREKOMENDASIKAN"
    elif score >= 55:
        return "🥉 CUKUP BAGUS"
    else:
        return "⚠️ KURANG DISARANKAN"


def get_ai_analysis(duration: float, width: int, height: int,
                    file_size: float, title: str, is_vertical: bool) -> dict:
    """
    Dapatkan analisa dari Claude AI
    Return: dict berisi poin_unggulan dan perlu_diperhatikan
    """
    try:
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

        prompt = f"""Kamu adalah analis konten media sosial profesional.
Analisa clip video berikut dan berikan insight singkat dalam Bahasa Indonesia.

Info video:
- Judul: {title}
- Durasi: {int(duration)} detik
- Resolusi: {width}x{height}
- Ukuran file: {file_size} MB
- Orientasi: {"Vertikal (cocok untuk Shorts/Reels/TikTok)" if is_vertical else "Horizontal (cocok untuk YouTube/Facebook)"}

Berikan respons dalam format JSON seperti ini (tanpa markdown, langsung JSON):
{{
    "poin_unggulan": [
        "poin 1",
        "poin 2",
        "poin 3"
    ],
    "perlu_diperhatikan": [
        "saran 1",
        "saran 2"
    ]
}}

Maksimal 3 poin unggulan dan 2 perlu diperhatikan. Singkat dan langsung ke poin."""

        message = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}]
        )

        import json
        response_text = message.content[0].text.strip()
        # Bersihkan jika ada markdown
        response_text = response_text.replace('```json', '').replace('```', '').strip()
        result = json.loads(response_text)
        return result

    except Exception as e:
        # Fallback jika AI gagal
        return get_fallback_analysis(duration, width, height, is_vertical)


def get_fallback_analysis(duration: float, width: int, height: int, is_vertical: bool) -> dict:
    """Analisa fallback jika AI tidak tersedia"""
    poin_unggulan = []
    perlu_diperhatikan = []

    # Poin unggulan
    if 15 <= duration <= 60:
        poin_unggulan.append("Durasi ideal untuk konten Shorts/Reels")
    elif 60 < duration <= 180:
        poin_unggulan.append("Durasi pas untuk konten YouTube reguler")

    if width >= 1280 and height >= 720:
        poin_unggulan.append("Kualitas video HD, jernih dan profesional")

    if is_vertical:
        poin_unggulan.append("Format vertikal optimal untuk platform mobile")
    else:
        poin_unggulan.append("Format horizontal cocok untuk YouTube & Facebook")

    # Perlu diperhatikan
    if duration > 60 and is_vertical:
        perlu_diperhatikan.append("Durasi terlalu panjang untuk format Shorts (maks 60 detik)")

    if duration < 15:
        perlu_diperhatikan.append("Durasi sangat pendek, mungkin kurang informatif")

    if not poin_unggulan:
        poin_unggulan.append("Video siap untuk diupload ke media sosial")

    if not perlu_diperhatikan:
        perlu_diperhatikan.append("Pastikan konten awal video langsung menarik perhatian")

    return {
        'poin_unggulan': poin_unggulan,
        'perlu_diperhatikan': perlu_diperhatikan
    }


def format_score_report(analysis: dict) -> str:
    """
    Format laporan skor menjadi teks Telegram
    Return: string pesan laporan
    """
    scores = analysis['scores']
    platforms = ', '.join(analysis['best_platforms'])
    ai = analysis['ai_analysis']
    duration_str = f"{int(analysis['duration'])} detik"

    # Buat progress bar untuk tiap skor
    viral_bar = progress_bar(scores['viral'], 100)
    retention_bar = progress_bar(scores['retention'], 100)
    resolution_bar = progress_bar(scores['resolution'], 100)

    poin_unggulan = '\n'.join([f"  • {p}" for p in ai.get('poin_unggulan', [])])
    perlu_diperhatikan = '\n'.join([f"  • {p}" for p in ai.get('perlu_diperhatikan', [])])

    report = (
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📹 *CLIP {analysis['index']} — {analysis['title']}*\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{analysis['recommendation']}\n"
        f"🎯 *Skor Keseluruhan: {analysis['overall_score']}%*\n\n"
        f"📊 *Analisa Performa:*\n"
        f"  🔥 Potensi Viral    : {viral_bar}\n"
        f"  👁️ Kualitas Video   : {resolution_bar}\n"
        f"  ⏱️ Retensi Penonton : {retention_bar}\n"
        f"  ⏰ Durasi           : {duration_str}\n"
        f"  📐 Resolusi         : {analysis['resolution']}\n"
        f"  💾 Ukuran File      : {analysis['file_size']} MB\n"
        f"  📱 Cocok untuk      : {platforms}\n\n"
        f"✅ *Poin Unggulan:*\n{poin_unggulan}\n\n"
        f"💡 *Perlu Diperhatikan:*\n{perlu_diperhatikan}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    )

    return report