import re
import fitz  # PyMuPDF


def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Ekstrak semua teks dari file PDF
    Return: string teks lengkap
    """
    try:
        doc = fitz.open(pdf_path)
        full_text = ""
        for page in doc:
            full_text += page.get_text()
        doc.close()
        return full_text.strip()
    except Exception as e:
        raise RuntimeError(f"Gagal membaca PDF: {e}")


def parse_clip_instructions(pdf_path: str) -> list:
    """
    Parse instruksi clip dari file PDF
    Return: list of dict berisi instruksi tiap clip

    Format PDF yang didukung:
    CLIP 1
    - Waktu: 00:10 - 01:30
    - Judul: Nama Clip
    - Watermark: Teks watermark (opsional)
    - Posisi: Kanan Bawah (opsional)
    - Format: mp4
    - Resolusi: 720p
    - Vertikal: ya/tidak
    """
    text = extract_text_from_pdf(pdf_path)
    clips = []

    # Split berdasarkan penanda CLIP
    clip_blocks = re.split(r'CLIP\s+\d+', text, flags=re.IGNORECASE)

    # Hapus elemen pertama jika kosong
    clip_blocks = [b.strip() for b in clip_blocks if b.strip()]

    for i, block in enumerate(clip_blocks):
        clip = parse_single_clip(block, index=i + 1)
        if clip:
            clips.append(clip)

    # Jika tidak ada format CLIP, coba parse format sederhana
    if not clips:
        clips = parse_simple_format(text)

    return clips


def parse_single_clip(block: str, index: int) -> dict:
    """
    Parse satu blok instruksi clip
    Return: dict instruksi atau None jika gagal
    """
    clip = {
        'index': index,
        'title': f'Clip {index}',
        'start_time': None,
        'end_time': None,
        'watermark': None,
        'watermark_position': 'Kanan Bawah',
        'format': 'mp4',
        'resolution': '720p',
        'vertical': False,
        'compress': True,
    }

    lines = block.strip().split('\n')

    for line in lines:
        line = line.strip().lstrip('-•*').strip()

        # Judul
        if re.match(r'judul\s*:', line, re.IGNORECASE):
            clip['title'] = re.sub(r'judul\s*:', '', line, flags=re.IGNORECASE).strip()

        # Waktu (format: 00:10 - 01:30 atau 00:10-01:30)
        elif re.match(r'waktu\s*:', line, re.IGNORECASE):
            time_part = re.sub(r'waktu\s*:', '', line, flags=re.IGNORECASE).strip()
            times = re.split(r'\s*[-–]\s*', time_part)
            if len(times) >= 2:
                clip['start_time'] = times[0].strip()
                clip['end_time'] = times[1].strip()

        # Watermark
        elif re.match(r'watermark\s*:', line, re.IGNORECASE):
            wm = re.sub(r'watermark\s*:', '', line, flags=re.IGNORECASE).strip()
            if wm.lower() not in ['tidak', 'no', 'none', '-']:
                clip['watermark'] = wm

        # Posisi watermark
        elif re.match(r'posisi\s*:', line, re.IGNORECASE):
            pos = re.sub(r'posisi\s*:', '', line, flags=re.IGNORECASE).strip()
            valid_positions = ['Kiri Atas', 'Kanan Atas', 'Kiri Bawah', 'Kanan Bawah', 'Tengah']
            for vp in valid_positions:
                if vp.lower() in pos.lower():
                    clip['watermark_position'] = vp
                    break

        # Format
        elif re.match(r'format\s*:', line, re.IGNORECASE):
            fmt = re.sub(r'format\s*:', '', line, flags=re.IGNORECASE).strip().lower()
            fmt = re.sub(r'[^a-z0-9]', '', fmt)
            if fmt in ['mp4', 'mkv', 'avi', 'mov', 'webm']:
                clip['format'] = fmt

        # Resolusi
        elif re.match(r'resolusi\s*:', line, re.IGNORECASE):
            res = re.sub(r'resolusi\s*:', '', line, flags=re.IGNORECASE).strip().lower()
            if '1080' in res:
                clip['resolution'] = '1080p'
            elif '720' in res:
                clip['resolution'] = '720p'
            elif '480' in res:
                clip['resolution'] = '480p'
            elif '360' in res:
                clip['resolution'] = '360p'

        # Vertikal (untuk Shorts/Reels)
        elif re.match(r'vertikal\s*:', line, re.IGNORECASE):
            val = re.sub(r'vertikal\s*:', '', line, flags=re.IGNORECASE).strip().lower()
            clip['vertical'] = val in ['ya', 'yes', 'true', '1', 'iya']

        # Kompres
        elif re.match(r'kompres\s*:', line, re.IGNORECASE):
            val = re.sub(r'kompres\s*:', '', line, flags=re.IGNORECASE).strip().lower()
            clip['compress'] = val not in ['tidak', 'no', 'false', '0']

    # Validasi: harus ada waktu start dan end
    if not clip['start_time'] or not clip['end_time']:
        return None

    return clip


def parse_simple_format(text: str) -> list:
    """
    Parse format sederhana jika tidak ada penanda CLIP
    Contoh: "00:10-01:30, 03:00-04:45"
    """
    clips = []
    # Cari semua pola waktu XX:XX - XX:XX
    pattern = r'(\d{1,2}:\d{2}(?::\d{2})?)\s*[-–]\s*(\d{1,2}:\d{2}(?::\d{2})?)'
    matches = re.findall(pattern, text)

    for i, (start, end) in enumerate(matches):
        clips.append({
            'index': i + 1,
            'title': f'Clip {i + 1}',
            'start_time': start,
            'end_time': end,
            'watermark': None,
            'watermark_position': 'Kanan Bawah',
            'format': 'mp4',
            'resolution': '720p',
            'vertical': False,
            'compress': True,
        })

    return clips


def extract_youtube_url(pdf_path: str) -> str:
    """
    Cari URL YouTube di dalam PDF (jika ada)
    Return: URL string atau None
    """
    text = extract_text_from_pdf(pdf_path)
    pattern = r'(https?://)?(www\.)?(youtube\.com/watch\?v=|youtu\.be/)[\w\-]+'
    match = re.search(pattern, text)
    if match:
        url = match.group()
        if not url.startswith('http'):
            url = 'https://' + url
        return url
    return None