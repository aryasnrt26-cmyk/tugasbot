import logging
import json
import os
import threading
from datetime import datetime, date, timedelta
from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler,
)

# ── Flask keep-alive (wajib untuk Koyeb agar tidak sleep) ────────────────────
flask_app = Flask(__name__)

@flask_app.route("/")
def home():
    return "Bot pengingat tugas aktif!", 200

def jalankan_flask():
    port = int(os.getenv("PORT", 8080))
    flask_app.run(host="0.0.0.0", port=port)

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ── Config ────────────────────────────────────────────────────────────────────
BOT_TOKEN = os.getenv("BOT_TOKEN", "ISI_TOKEN_KAMU_DISINI")
DATA_FILE = "tasks.json"

MATA_KULIAH = [
    "Steganografi",
    "Simetrik",
    "Etos Sandi",
    "Fungsi Hash",
    "OpsKamsib",
    "Asimetrik",
    "TIP",
]

# ConversationHandler states
CHOOSE_MK, INPUT_DETAIL, CHOOSE_DEADLINE = range(3)

# ── Penyimpanan Data ──────────────────────────────────────────────────────────
def load_tasks() -> list:
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def save_tasks(tasks: list):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(tasks, f, ensure_ascii=False, indent=2)


# ── Helper ────────────────────────────────────────────────────────────────────
def get_active_tasks() -> list:
    today = date.today().isoformat()
    return [t for t in load_tasks() if t["deadline"] >= today]


def deadline_keyboard(base_date: date | None = None):
    if base_date is None:
        base_date = date.today()
    options = []
    row = []
    for i in range(1, 15):
        d = base_date + timedelta(days=i)
        label = d.strftime("%d %b")
        cb = f"deadline_{d.isoformat()}"
        row.append(InlineKeyboardButton(label, callback_data=cb))
        if len(row) == 4:
            options.append(row)
            row = []
    if row:
        options.append(row)
    options.append([InlineKeyboardButton("❌ Batal", callback_data="cancel")])
    return InlineKeyboardMarkup(options)


def mk_keyboard():
    rows = []
    row = []
    for i, mk in enumerate(MATA_KULIAH):
        row.append(InlineKeyboardButton(mk, callback_data=f"mk_{mk}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton("❌ Batal", callback_data="cancel")])
    return InlineKeyboardMarkup(rows)


# ── Command Handlers ──────────────────────────────────────────────────────────
async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = (
        "👋 *Halo! Saya Bot Pengingat Tugas Kelas* 📚\n\n"
        "Perintah yang tersedia:\n"
        "• /tambah\\_tugas — Tambah tugas baru\n"
        "• /daftar\\_tugas — Lihat semua tugas aktif\n"
        "• /hapus\\_tugas — Hapus tugas\n\n"
        "Pengingat otomatis dikirim setiap hari pukul *08.00*, *14.30*, dan *19.30* WIB 🔔"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


# ── Tambah Tugas: ConversationHandler ─────────────────────────────────────────
async def tambah_tugas(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 *Pilih Mata Kuliah:*",
        parse_mode="Markdown",
        reply_markup=mk_keyboard(),
    )
    return CHOOSE_MK


async def pilih_mk(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    mk = query.data.replace("mk_", "")
    ctx.user_data["mk"] = mk
    await query.edit_message_text(
        f"✏️ *Mata kuliah:* {mk}\n\nKetikkan *detail tugas* (deskripsi, nama file, dll):",
        parse_mode="Markdown",
    )
    return INPUT_DETAIL


async def input_detail(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    detail = update.message.text.strip()
    ctx.user_data["detail"] = detail
    mk = ctx.user_data["mk"]
    await update.message.reply_text(
        f"📅 *Mata kuliah:* {mk}\n"
        f"📝 *Detail:* {detail}\n\n"
        "Pilih *deadline* tugas:",
        parse_mode="Markdown",
        reply_markup=deadline_keyboard(),
    )
    return CHOOSE_DEADLINE


async def pilih_deadline(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    deadline_str = query.data.replace("deadline_", "")
    deadline_date = date.fromisoformat(deadline_str)

    tasks = load_tasks()
    new_task = {
        "id": int(datetime.now().timestamp()),
        "mk": ctx.user_data["mk"],
        "detail": ctx.user_data["detail"],
        "deadline": deadline_str,
        "chat_id": query.message.chat_id,
    }
    tasks.append(new_task)
    save_tasks(tasks)

    formatted = deadline_date.strftime("%A, %d %B %Y")
    await query.edit_message_text(
        f"✅ *Tugas berhasil ditambahkan!*\n\n"
        f"📚 *Mata Kuliah:* {new_task['mk']}\n"
        f"📝 *Detail:* {new_task['detail']}\n"
        f"📅 *Deadline:* {formatted}\n\n"
        f"Pengingat akan dikirim setiap hari hingga deadline.",
        parse_mode="Markdown",
    )
    return ConversationHandler.END


async def cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text("❌ Dibatalkan.")
    else:
        await update.message.reply_text("❌ Dibatalkan.")
    return ConversationHandler.END


# ── Daftar Tugas ──────────────────────────────────────────────────────────────
async def daftar_tugas(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    tasks = get_active_tasks()
    if not tasks:
        await update.message.reply_text("📭 Tidak ada tugas aktif saat ini.")
        return

    today = date.today()
    lines = ["📋 *Daftar Tugas Aktif:*\n"]
    for i, t in enumerate(tasks, 1):
        dl = date.fromisoformat(t["deadline"])
        sisa = (dl - today).days
        formatted_dl = dl.strftime("%d %b %Y")
        if sisa == 0:
            countdown = "🔴 *HARI INI!*"
        elif sisa == 1:
            countdown = "🟠 Besok"
        elif sisa <= 3:
            countdown = f"🟡 {sisa} hari lagi"
        else:
            countdown = f"🟢 {sisa} hari lagi"
        lines.append(
            f"*{i}. {t['mk']}*\n"
            f"   📝 {t['detail']}\n"
            f"   📅 {formatted_dl} — {countdown}\n"
        )
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


# ── Hapus Tugas ───────────────────────────────────────────────────────────────
async def hapus_tugas(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    tasks = get_active_tasks()
    if not tasks:
        await update.message.reply_text("📭 Tidak ada tugas untuk dihapus.")
        return
    rows = []
    for t in tasks:
        dl = date.fromisoformat(t["deadline"]).strftime("%d %b")
        label = f"🗑 {t['mk']} — {dl}"
        rows.append([InlineKeyboardButton(label, callback_data=f"hapus_{t['id']}")])
    rows.append([InlineKeyboardButton("❌ Batal", callback_data="cancel_hapus")])
    await update.message.reply_text(
        "Pilih tugas yang ingin dihapus:",
        reply_markup=InlineKeyboardMarkup(rows),
    )


async def konfirmasi_hapus(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "cancel_hapus":
        await query.edit_message_text("❌ Penghapusan dibatalkan.")
        return
    task_id = int(query.data.replace("hapus_", ""))
    tasks = load_tasks()
    tasks = [t for t in tasks if t["id"] != task_id]
    save_tasks(tasks)
    await query.edit_message_text("🗑️ Tugas berhasil dihapus!")


# ── Pengingat Otomatis ────────────────────────────────────────────────────────
async def kirim_pengingat(ctx: ContextTypes.DEFAULT_TYPE):
    tasks = get_active_tasks()
    if not tasks:
        return

    today = date.today()
    # Group by chat_id
    by_chat: dict[int, list] = {}
    for t in tasks:
        by_chat.setdefault(t["chat_id"], []).append(t)

    for chat_id, chat_tasks in by_chat.items():
        lines = ["🔔 *PENGINGAT TUGAS HARI INI* 🔔\n"]
        for t in chat_tasks:
            dl = date.fromisoformat(t["deadline"])
            sisa = (dl - today).days
            formatted_dl = dl.strftime("%d %b %Y")
            if sisa == 0:
                status = "🔴 *DEADLINE HARI INI!*"
            elif sisa == 1:
                status = "🟠 Deadline besok!"
            elif sisa <= 3:
                status = f"🟡 {sisa} hari lagi"
            else:
                status = f"🟢 {sisa} hari lagi"
            lines.append(
                f"📚 *{t['mk']}*\n"
                f"   {t['detail']}\n"
                f"   📅 {formatted_dl} — {status}\n"
            )
        try:
            await ctx.bot.send_message(
                chat_id=chat_id,
                text="\n".join(lines),
                parse_mode="Markdown",
            )
        except Exception as e:
            logger.error(f"Gagal kirim ke {chat_id}: {e}")


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    # ConversationHandler untuk tambah tugas
    conv = ConversationHandler(
        entry_points=[CommandHandler("tambah_tugas", tambah_tugas)],
        states={
            CHOOSE_MK: [CallbackQueryHandler(pilih_mk, pattern="^mk_")],
            INPUT_DETAIL: [MessageHandler(filters.TEXT & ~filters.COMMAND, input_detail)],
            CHOOSE_DEADLINE: [CallbackQueryHandler(pilih_deadline, pattern="^deadline_")],
        },
        fallbacks=[
            CallbackQueryHandler(cancel, pattern="^cancel$"),
            CommandHandler("cancel", cancel),
        ],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv)
    app.add_handler(CommandHandler("daftar_tugas", daftar_tugas))
    app.add_handler(CommandHandler("hapus_tugas", hapus_tugas))
    app.add_handler(CallbackQueryHandler(konfirmasi_hapus, pattern="^hapus_|^cancel_hapus$"))

    # Jadwal pengingat: 08.00, 14.30, 19.30 WIB (UTC+7 → UTC)
    jq = app.job_queue
    jq.run_daily(kirim_pengingat, time=datetime.strptime("01:00", "%H:%M").time())  # 08.00 WIB
    jq.run_daily(kirim_pengingat, time=datetime.strptime("07:30", "%H:%M").time())  # 14.30 WIB
    jq.run_daily(kirim_pengingat, time=datetime.strptime("12:30", "%H:%M").time())  # 19.30 WIB

    # Jalankan Flask di thread terpisah (agar Koyeb tidak sleep)
    t = threading.Thread(target=jalankan_flask, daemon=True)
    t.start()
    logger.info("Flask keep-alive berjalan...")

    logger.info("Bot berjalan...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
