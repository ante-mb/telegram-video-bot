import os
import re
import asyncio
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters, ConversationHandler
)
from config import BOT_TOKEN, TEMP_DIR, WATERMARK_POSITIONS, SUPPORTED_FORMATS
from downloader import download_youtube
from editor import (
    cut_by_time, cut_by_subtitle, add_watermark,
    compress_video, convert_format, get_video_duration
)
from pdf_parser import parse_clip_instructions, extract_youtube_url
from scorer import analyze_clip, format_score_report
from utils import cleanup_files, format_duration, get_file_size_mb, ensure_temp_dir

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# States untuk ConversationHandler
(
    WAITING_URL,
    WAITING_INPUT_TYPE,
    WAITING_ACTION,
    WAITING_START_TIME,
    WAITING_END_TIME,
    WAITING_WATERMARK_CHOICE,
    WAITING_WATERMARK_TEXT,
    WAITING_WATERMARK_POSITION,
    WAITING_FORMAT_CHOICE,
    WAITING_RESOLUTION,
    WAITING_PDF,
    PROCESSING,
) = range(12)

# Simpan data sementara per user
user_sessions = {}


# ─── COMMAND HANDLERS ───────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎬 *Selamat datang di Video Clipper Bot!*\n\n"
        "Bot ini bisa membantu kamu:\n"
        "✂️ Potong video YouTube berdasarkan waktu\n"
        "📝 Potong otomatis berdasarkan subtitle\n"
        "💧 Tambah watermark teks (opsional)\n"
        "🗜️ Kompres & ubah format video\n"
        "🤖 Analisa AI + skor potensi viral tiap clip\n\n"
        "Ketik /clip untuk mulai!",
        parse_mode='Markdown'
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 *Cara Pakai Bot:*\n\n"
        "1. Ketik /clip\n"
        "2. Kirim URL YouTube\n"
        "3. Pilih metode input (prompt atau PDF)\n"
        "4. Ikuti instruksi bot\n"
        "5. Tunggu hasil clip + laporan AI\n\n"
        "📄 *Format PDF Ketentuan:*\n"
        "```\n"
        "CLIP 1\n"
        "- Waktu: 00:10 - 01:30\n"
        "- Judul: Nama Clip\n"
        "- Watermark: Teks (opsional)\n"
        "- Resolusi: 720p\n"
        "- Vertikal: ya/tidak\n\n"
        "CLIP 2\n"
        "- Waktu: 03:00 - 04:45\n"
        "- Judul: Highlight\n"
        "```\n\n"
        "Ketik /cancel untuk batalkan proses.",
        parse_mode='Markdown'
    )


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id in user_sessions:
        # Bersihkan file temp jika ada
        session = user_sessions[user_id]
        if 'video_path' in session:
            cleanup_files(session['video_path'])
        del user_sessions[user_id]

    await update.message.reply_text("❌ Proses dibatalkan. Ketik /clip untuk mulai lagi.")
    return ConversationHandler.END


# ─── CONVERSATION HANDLERS ───────────────────────────────────────

async def clip_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_sessions[user_id] = {}
    ensure_temp_dir()

    await update.message.reply_text(
        "🔗 Kirim URL YouTube yang ingin kamu proses:\n\n"
        "Contoh: https://youtube.com/watch?v=xxxxx"
    )
    return WAITING_URL


async def receive_url(update: Update, context: ContextTypes.DEFAULT_TYPE):
    url = update.message.text.strip()
    user_id = update.effective_user.id

    if not re.match(r'(https?://)?(www\.)?(youtube\.com|youtu\.be)/.+', url):
        await update.message.reply_text(
            "❌ URL tidak valid!\n"
            "Kirim URL YouTube yang benar.\n"
            "Contoh: https://youtube.com/watch?v=xxxxx"
        )
        return WAITING_URL

    msg = await update.message.reply_text("⏬ Mengunduh video... Mohon tunggu.")

    try:
        video_path, info = await download_youtube(url)
        user_sessions[user_id]['video_path'] = video_path
        user_sessions[user_id]['url'] = url
        user_sessions[user_id]['info'] = info
        user_sessions[user_id]['clips'] = []

        duration = format_duration(info.get('duration', 0))
        title = info.get('title', 'Unknown')[:50]

        await msg.edit_text(
            f"✅ *Video berhasil diunduh!*\n\n"
            f"📹 {title}\n"
            f"⏱️ Durasi: {duration}\n\n"
            f"Pilih cara input instruksi clip:",
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("💬 Ketik Prompt Langsung", callback_data="input_prompt")],
                [InlineKeyboardButton("📄 Upload File PDF", callback_data="input_pdf")],
            ])
        )
        return WAITING_INPUT_TYPE

    except Exception as e:
        logger.error(f"Download error: {e}")
        await msg.edit_text(f"❌ Gagal mengunduh video.\n\nError: {str(e)[:200]}")
        return ConversationHandler.END


async def handle_input_type(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id

    if query.data == "input_prompt":
        user_sessions[user_id]['input_type'] = 'prompt'
        await show_action_menu(query)
        return WAITING_ACTION

    elif query.data == "input_pdf":
        user_sessions[user_id]['input_type'] = 'pdf'
        await query.edit_message_text(
            "📄 Upload file PDF ketentuan clip kamu.\n\n"
            "Format PDF yang didukung:\n"
            "```\n"
            "CLIP 1\n"
            "- Waktu: 00:10 - 01:30\n"
            "- Judul: Nama Clip\n"
            "- Watermark: Teks (opsional)\n"
            "- Resolusi: 720p\n"
            "- Vertikal: tidak\n"
            "```",
            parse_mode='Markdown'
        )
        return WAITING_PDF


async def show_action_menu(query):
    await query.edit_message_text(
        "⚙️ *Pilih aksi untuk clip ini:*",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✂️ Potong berdasarkan Waktu", callback_data="act_cut_time")],
            [InlineKeyboardButton("📝 Potong berdasarkan Subtitle", callback_data="act_cut_subtitle")],
            [InlineKeyboardButton("🚀 Proses Semua Clip", callback_data="act_process")],
            [InlineKeyboardButton("❌ Batal", callback_data="act_cancel")],
        ])
    )


async def handle_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id

    if query.data == "act_cut_time":
        await query.edit_message_text(
            "⏰ Masukkan waktu *awal* potongan:\n\n"
            "Format: `MM:SS` atau `HH:MM:SS`\n"
            "Contoh: `01:30` atau `00:01:30`",
            parse_mode='Markdown'
        )
        return WAITING_START_TIME

    elif query.data == "act_cut_subtitle":
        user_id_data = user_sessions[user_id]
        video_path = user_id_data['video_path']
        url = user_id_data['url']

        msg = await query.edit_message_text("📝 Mengunduh subtitle... Mohon tunggu.")

        try:
            from downloader import download_subtitles
            subtitle_path = await download_subtitles(url)

            if not subtitle_path:
                await msg.edit_text(
                    "❌ Subtitle tidak tersedia untuk video ini.\n"
                    "Coba gunakan metode potong berdasarkan waktu.",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("✂️ Potong Berdasarkan Waktu", callback_data="act_cut_time")],
                    ])
                )
                return WAITING_ACTION

            user_sessions[user_id]['subtitle_path'] = subtitle_path
            await msg.edit_text(
                "✅ Subtitle berhasil diunduh!\n\n"
                "Video akan dipotong otomatis per segmen subtitle.\n"
                "Lanjutkan?",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("✅ Ya, Proses Sekarang", callback_data="act_process_subtitle")],
                    [InlineKeyboardButton("❌ Batal", callback_data="act_cancel")],
                ])
            )
            return WAITING_ACTION

        except Exception as e:
            await msg.edit_text(f"❌ Gagal mengunduh subtitle: {str(e)[:200]}")
            return ConversationHandler.END

    elif query.data == "act_process_subtitle":
        await process_subtitle_clips(query, user_id, context)
        return ConversationHandler.END

    elif query.data == "act_process":
        await process_all_clips(query, user_id, context)
        return ConversationHandler.END

    elif query.data == "act_cancel":
        await cancel_from_query(query, user_id)
        return ConversationHandler.END


async def receive_start_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    start_time = update.message.text.strip()

    try:
        from utils import parse_time_to_seconds
        parse_time_to_seconds(start_time)  # Validasi format
        user_sessions[user_id]['current_start'] = start_time

        await update.message.reply_text(
            f"✅ Waktu awal: `{start_time}`\n\n"
            "⏰ Sekarang masukkan waktu *akhir* potongan:\n\n"
            "Format: `MM:SS` atau `HH:MM:SS`\n"
            "Contoh: `03:45` atau `00:03:45`",
            parse_mode='Markdown'
        )
        return WAITING_END_TIME

    except ValueError as e:
        await update.message.reply_text(
            f"❌ Format waktu tidak valid!\n"
            "Gunakan format `MM:SS` atau `HH:MM:SS`\n"
            "Contoh: `01:30`",
            parse_mode='Markdown'
        )
        return WAITING_START_TIME


async def receive_end_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    end_time = update.message.text.strip()

    try:
        from utils import parse_time_to_seconds
        start_sec = parse_time_to_seconds(user_sessions[user_id]['current_start'])
        end_sec = parse_time_to_seconds(end_time)

        if end_sec <= start_sec:
            await update.message.reply_text(
                "❌ Waktu akhir harus lebih besar dari waktu awal!\n"
                "Coba lagi:"
            )
            return WAITING_END_TIME

        user_sessions[user_id]['current_end'] = end_time

        # Tanya watermark
        await update.message.reply_text(
            f"✅ Waktu potongan: `{user_sessions[user_id]['current_start']}` → `{end_time}`\n\n"
            "💧 Apakah ingin menambahkan watermark?",
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ Ya, tambah watermark", callback_data="wm_yes")],
                [InlineKeyboardButton("❌ Tidak perlu", callback_data="wm_no")],
            ])
        )
        return WAITING_WATERMARK_CHOICE

    except ValueError:
        await update.message.reply_text(
            "❌ Format waktu tidak valid!\n"
            "Gunakan format `MM:SS` atau `HH:MM:SS`",
            parse_mode='Markdown'
        )
        return WAITING_END_TIME


async def handle_watermark_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id

    if query.data == "wm_yes":
        await query.edit_message_text(
            "💧 Ketik teks watermark yang ingin ditambahkan:\n\n"
            "Contoh: `© Channel Kamu 2025`",
            parse_mode='Markdown'
        )
        return WAITING_WATERMARK_TEXT

    elif query.data == "wm_no":
        user_sessions[user_id]['watermark'] = None
        await ask_format(query, user_id)
        return WAITING_FORMAT_CHOICE


async def receive_watermark_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    watermark_text = update.message.text.strip()
    user_sessions[user_id]['watermark_text'] = watermark_text

    # Tanya posisi watermark
    keyboard = [
        [InlineKeyboardButton("↖️ Kiri Atas", callback_data="pos_Kiri Atas"),
         InlineKeyboardButton("↗️ Kanan Atas", callback_data="pos_Kanan Atas")],
        [InlineKeyboardButton("↙️ Kiri Bawah", callback_data="pos_Kiri Bawah"),
         InlineKeyboardButton("↘️ Kanan Bawah", callback_data="pos_Kanan Bawah")],
        [InlineKeyboardButton("⊙ Tengah", callback_data="pos_Tengah")],
    ]

    await update.message.reply_text(
        f"✅ Watermark: `{watermark_text}`\n\n"
        "📍 Pilih posisi watermark:",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return WAITING_WATERMARK_POSITION


async def handle_watermark_position(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id

    position = query.data.replace("pos_", "")
    user_sessions[user_id]['watermark_position'] = position

    await ask_format(query, user_id)
    return WAITING_FORMAT_CHOICE


async def ask_format(query, user_id):
    await query.edit_message_text(
        "🎬 Pilih format & orientasi video output:",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("📺 Horizontal 720p (YouTube/FB)", callback_data="fmt_h_720")],
            [InlineKeyboardButton("📺 Horizontal 1080p (YouTube HD)", callback_data="fmt_h_1080")],
            [InlineKeyboardButton("📱 Vertikal 9:16 (Shorts/TikTok/Reels)", callback_data="fmt_v_1080")],
            [InlineKeyboardButton("📦 Kompres Saja (hemat ukuran)", callback_data="fmt_compress")],
        ])
    )


async def handle_format_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id

    fmt_map = {
        'fmt_h_720': {'resolution': '720p', 'vertical': False, 'compress': False},
        'fmt_h_1080': {'resolution': '1080p', 'vertical': False, 'compress': False},
        'fmt_v_1080': {'resolution': '1080p', 'vertical': True, 'compress': False},
        'fmt_compress': {'resolution': '720p', 'vertical': False, 'compress': True},
    }

    fmt = fmt_map.get(query.data, fmt_map['fmt_h_720'])
    user_sessions[user_id]['format_settings'] = fmt

    # Simpan clip ke daftar
    clip = {
        'start_time': user_sessions[user_id].get('current_start'),
        'end_time': user_sessions[user_id].get('current_end'),
        'watermark': user_sessions[user_id].get('watermark_text'),
        'watermark_position': user_sessions[user_id].get('watermark_position', 'Kanan Bawah'),
        'title': f"Clip {len(user_sessions[user_id]['clips']) + 1}",
        **fmt
    }
    user_sessions[user_id]['clips'].append(clip)

    n_clips = len(user_sessions[user_id]['clips'])

    await query.edit_message_text(
        f"✅ Clip {n_clips} ditambahkan!\n\n"
        f"Ingin menambah clip lagi atau langsung proses?",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Tambah Clip Lagi", callback_data="act_cut_time")],
            [InlineKeyboardButton("🚀 Proses Semua Clip", callback_data="act_process")],
        ])
    )
    return WAITING_ACTION


async def receive_pdf(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if not update.message.document:
        await update.message.reply_text("❌ Kirim file PDF, bukan teks biasa.")
        return WAITING_PDF

    if not update.message.document.file_name.lower().endswith('.pdf'):
        await update.message.reply_text("❌ File harus berformat PDF!")
        return WAITING_PDF

    msg = await update.message.reply_text("📄 Membaca file PDF... Mohon tunggu.")

    try:
        # Download PDF dari Telegram
        pdf_file = await update.message.document.get_file()
        pdf_path = os.path.join(TEMP_DIR, f"instructions_{user_id}.pdf")
        await pdf_file.download_to_drive(pdf_path)

        # Parse instruksi dari PDF
        clips = parse_clip_instructions(pdf_path)
        cleanup_files(pdf_path)

        if not clips:
            await msg.edit_text(
                "❌ Tidak ada instruksi clip yang valid di PDF.\n\n"
                "Pastikan format PDF sesuai. Ketik /help untuk lihat contoh format."
            )
            return WAITING_PDF

        user_sessions[user_id]['clips'] = clips

        clip_summary = "\n".join([
            f"  • Clip {c['index']}: {c['title']} ({c['start_time']} → {c['end_time']})"
            for c in clips
        ])

        await msg.edit_text(
            f"✅ *{len(clips)} clip ditemukan dari PDF:*\n\n"
            f"{clip_summary}\n\n"
            "Mulai proses sekarang?",
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🚀 Ya, Proses Sekarang", callback_data="act_process")],
                [InlineKeyboardButton("❌ Batal", callback_data="act_cancel")],
            ])
        )
        return WAITING_ACTION

    except Exception as e:
        logger.error(f"PDF error: {e}")
        await msg.edit_text(f"❌ Gagal membaca PDF: {str(e)[:200]}")
        return WAITING_PDF


# ─── PROCESSING ─────────────────────────────────────────────────

async def process_all_clips(query, user_id: int, context: ContextTypes.DEFAULT_TYPE):
    session = user_sessions.get(user_id, {})
    clips = session.get('clips', [])
    video_path = session.get('video_path')

    if not clips:
        await query.edit_message_text("❌ Tidak ada clip yang perlu diproses.")
        return

    await query.edit_message_text(
        f"⚙️ Memproses {len(clips)} clip...\n"
        "Mohon tunggu, ini mungkin butuh beberapa menit."
    )

    results = []
    all_temp_files = [video_path]

    for i, clip in enumerate(clips):
        try:
            status_text = f"⚙️ Memproses clip {i+1}/{len(clips)}: *{clip['title']}*..."
            await query.edit_message_text(status_text, parse_mode='Markdown')

            current_path = video_path

            # 1. Potong berdasarkan waktu
            cut_path = cut_by_time(
                current_path,
                clip['start_time'],
                clip['end_time'],
                f"clip_{user_id}_{i+1}_cut.mp4"
            )
            all_temp_files.append(cut_path)
            current_path = cut_path

            # 2. Tambah watermark jika ada
            if clip.get('watermark'):
                wm_path = add_watermark(
                    current_path,
                    clip['watermark'],
                    clip.get('watermark_position', 'Kanan Bawah')
                )
                all_temp_files.append(wm_path)
                current_path = wm_path

            # 3. Kompres atau convert format
            if clip.get('compress'):
                final_path = compress_video(current_path, resolution=clip.get('resolution', '720p'))
            else:
                final_path = convert_format(
                    current_path,
                    vertical=clip.get('vertical', False)
                )
            all_temp_files.append(final_path)

            # 4. Analisa AI
            analysis = analyze_clip(final_path, title=clip['title'], index=i+1)
            report = format_score_report(analysis)

            results.append({
                'path': final_path,
                'title': clip['title'],
                'report': report,
                'score': analysis['overall_score']
            })

        except Exception as e:
            logger.error(f"Error processing clip {i+1}: {e}")
            results.append({
                'path': None,
                'title': clip['title'],
                'report': f"❌ Clip {i+1} gagal diproses: {str(e)[:100]}",
                'score': 0
            })

    # Urutkan berdasarkan skor (tertinggi dulu)
    results.sort(key=lambda x: x['score'], reverse=True)

    # Kirim hasil
    await query.edit_message_text(
        f"✅ Semua clip selesai diproses!\n"
        f"Mengirim {len([r for r in results if r['path']])} video..."
    )

    sent_count = 0
    for result in results:
        if result['path'] and os.path.exists(result['path']):
            file_size = get_file_size_mb(result['path'])

            if file_size > 50:
                await context.bot.send_message(
                    chat_id=user_id,
                    text=f"⚠️ *{result['title']}* terlalu besar ({file_size}MB) untuk dikirim via Telegram.\n"
                         "Coba kompres dengan resolusi lebih rendah.",
                    parse_mode='Markdown'
                )
                continue

            # Kirim video
            with open(result['path'], 'rb') as video_file:
                await context.bot.send_video(
                    chat_id=user_id,
                    video=video_file,
                    caption=f"🎬 *{result['title']}*",
                    parse_mode='Markdown',
                    supports_streaming=True
                )

            # Kirim laporan
            await context.bot.send_message(
                chat_id=user_id,
                text=result['report'],
                parse_mode='Markdown'
            )
            sent_count += 1

        elif result['path'] is None:
            await context.bot.send_message(
                chat_id=user_id,
                text=result['report']
            )

    # Ringkasan akhir
    best = results[0] if results else None
    summary = (
        f"🎉 *Selesai! {sent_count} clip berhasil dikirim.*\n\n"
    )
    if best and best['path']:
        summary += f"🏆 *Clip terbaik:* {best['title']} (Skor: {best['score']}%)\n"

    summary += "\nKetik /clip untuk memproses video lain."

    await context.bot.send_message(
        chat_id=user_id,
        text=summary,
        parse_mode='Markdown'
    )

    # Bersihkan semua file temp
    cleanup_files(*all_temp_files)
    if user_id in user_sessions:
        del user_sessions[user_id]


async def process_subtitle_clips(query, user_id: int, context: ContextTypes.DEFAULT_TYPE):
    session = user_sessions.get(user_id, {})
    video_path = session.get('video_path')
    subtitle_path = session.get('subtitle_path')

    await query.edit_message_text("⚙️ Memotong video berdasarkan subtitle... Mohon tunggu.")

    try:
        from editor import cut_by_subtitle
        clip_results = cut_by_subtitle(video_path, subtitle_path)

        if not clip_results:
            await query.edit_message_text("❌ Tidak ada segmen yang berhasil dipotong.")
            return

        await query.edit_message_text(
            f"✅ {len(clip_results)} segmen berhasil dipotong!\nMengirim video..."
        )

        for i, (clip_path, subtitle_text) in enumerate(clip_results[:10]):  # Maks 10 clip
            if os.path.exists(clip_path):
                analysis = analyze_clip(clip_path, title=f"Segmen {i+1}", index=i+1)
                report = format_score_report(analysis)

                with open(clip_path, 'rb') as vf:
                    await context.bot.send_video(
                        chat_id=user_id,
                        video=vf,
                        caption=f"📝 *Segmen {i+1}*\n_{subtitle_text[:100]}_",
                        parse_mode='Markdown'
                    )

                await context.bot.send_message(
                    chat_id=user_id,
                    text=report,
                    parse_mode='Markdown'
                )

        await context.bot.send_message(
            chat_id=user_id,
            text="🎉 Semua segmen berhasil dikirim!\nKetik /clip untuk video lain.",
            parse_mode='Markdown'
        )

        cleanup_files(video_path, subtitle_path)
        if user_id in user_sessions:
            del user_sessions[user_id]

    except Exception as e:
        logger.error(f"Subtitle processing error: {e}")
        await query.edit_message_text(f"❌ Gagal memproses subtitle: {str(e)[:200]}")


async def cancel_from_query(query, user_id: int):
    if user_id in user_sessions:
        session = user_sessions[user_id]
        if 'video_path' in session:
            cleanup_files(session['video_path'])
        del user_sessions[user_id]
    await query.edit_message_text("❌ Proses dibatalkan. Ketik /clip untuk mulai lagi.")


# ─── MAIN ────────────────────────────────────────────────────────

def main():
    if not BOT_TOKEN:
        raise ValueError("BOT_TOKEN tidak ditemukan! Set di environment variable.")

    ensure_temp_dir()
    app = Application.builder().token(BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler('clip', clip_start)],
        states={
            WAITING_URL: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_url)],
            WAITING_INPUT_TYPE: [CallbackQueryHandler(handle_input_type)],
            WAITING_ACTION: [CallbackQueryHandler(handle_action)],
            WAITING_START_TIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_start_time)],
            WAITING_END_TIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_end_time)],
            WAITING_WATERMARK_CHOICE: [CallbackQueryHandler(handle_watermark_choice)],
            WAITING_WATERMARK_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_watermark_text)],
            WAITING_WATERMARK_POSITION: [CallbackQueryHandler(handle_watermark_position)],
            WAITING_FORMAT_CHOICE: [CallbackQueryHandler(handle_format_choice)],
            WAITING_PDF: [MessageHandler(filters.Document.ALL, receive_pdf)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
        allow_reentry=True,
    )

    app.add_handler(CommandHandler('start', start))
    app.add_handler(CommandHandler('help', help_command))
    app.add_handler(conv_handler)

    logger.info("✅ Bot started successfully!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()