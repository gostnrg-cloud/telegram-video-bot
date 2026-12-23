import os
import sqlite3
import threading
from flask import Flask
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters
)

TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])
DB_PATH = os.environ.get("DB_PATH", "videos.db")

app = Flask(__name__)

@app.get("/")
def health():
    return "Telegram Video Bot is running."

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            file_id TEXT NOT NULL
        )
    """)
    return conn

def is_admin(user_id):
    return user_id == ADMIN_ID

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [[InlineKeyboardButton("🎬 ভিডিও দেখুন", callback_data="list")]]
    if is_admin(update.effective_user.id):
        keyboard.append([InlineKeyboardButton("➕ ভিডিও আপলোড নির্দেশনা", callback_data="admin_help")])
    await update.message.reply_text(
        "স্বাগতম! ভিডিও দেখতে নিচের বাটনে চাপ দিন।",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def help_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    await update.message.reply_text(
        "ভিডিও যোগ করতে Bot-এ একটি ভিডিও পাঠান। এরপর ভিডিওর নাম লিখুন।\n"
        "ভিডিও মুছতে /delete লিখে ভিডিও ID দিন।\n"
        "ভিডিও তালিকা দেখতে /adminlist লিখুন।"
    )

async def receive_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("দুঃখিত, শুধু Admin ভিডিও আপলোড করতে পারবেন।")
        return
    video = update.message.video or update.message.document
    if not video:
        return
    context.user_data["pending_file_id"] = video.file_id
    await update.message.reply_text("ভিডিওর নাম লিখে পাঠান:")

async def receive_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    file_id = context.user_data.pop("pending_file_id", None)
    if not file_id:
        return
    title = update.message.text.strip()[:100]
    with db() as conn:
        cur = conn.execute("INSERT INTO videos(title, file_id) VALUES (?, ?)", (title, file_id))
        video_id = cur.lastrowid
    await update.message.reply_text(f"✅ ভিডিও যোগ হয়েছে!\nID: {video_id}\nনাম: {title}")

async def adminlist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    with db() as conn:
        rows = conn.execute("SELECT id, title FROM videos ORDER BY id DESC").fetchall()
    if not rows:
        await update.message.reply_text("এখনো কোনো ভিডিও নেই।")
        return
    text = "\n".join(f"{vid}: {title}" for vid, title in rows)
    await update.message.reply_text("ভিডিও তালিকা:\n" + text)

async def delete_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("ব্যবহার: /delete VIDEO_ID")
        return
    vid = int(context.args[0])
    with db() as conn:
        cur = conn.execute("DELETE FROM videos WHERE id = ?", (vid,))
    await update.message.reply_text("ভিডিও মুছে ফেলা হয়েছে।" if cur.rowcount else "এই ID পাওয়া যায়নি।")

async def show_list(query):
    with db() as conn:
        rows = conn.execute("SELECT id, title FROM videos ORDER BY id DESC").fetchall()
    if not rows:
        await query.edit_message_text(
            "এখনো কোনো ভিডিও আপলোড করা হয়নি।",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Home", callback_data="home")]])
        )
        return
    keyboard = [[InlineKeyboardButton(f"🎬 {title}", callback_data=f"video:{vid}")]
                for vid, title in rows]
    keyboard.append([InlineKeyboardButton("🏠 Home", callback_data="home")])
    await query.edit_message_text("আপনার পছন্দের ভিডিও নির্বাচন করুন:", reply_markup=InlineKeyboardMarkup(keyboard))

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    if data == "list":
        await show_list(query)
    elif data == "home":
        keyboard = [[InlineKeyboardButton("🎬 ভিডিও দেখুন", callback_data="list")]]
        if is_admin(query.from_user.id):
            keyboard.append([InlineKeyboardButton("➕ Admin Help", callback_data="admin_help")])
        await query.edit_message_text("🏠 Main Menu", reply_markup=InlineKeyboardMarkup(keyboard))
    elif data == "admin_help":
        if not is_admin(query.from_user.id):
            await query.answer("শুধু Admin-এর জন্য।", show_alert=True)
            return
        await query.edit_message_text(
            "ভিডিও Upload: এই Bot-এ ভিডিও পাঠান, তারপর ভিডিওর নাম লিখুন।\n"
            "/adminlist — ভিডিও তালিকা\n/delete ID — ভিডিও মুছুন",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Home", callback_data="home")]])
        )
    elif data.startswith("video:"):
        vid = int(data.split(":", 1)[1])
        with db() as conn:
            row = conn.execute("SELECT title, file_id FROM videos WHERE id = ?", (vid,)).fetchone()
        if not row:
            await query.edit_message_text("ভিডিওটি পাওয়া যায়নি।")
            return
        title, file_id = row
        # Send the selected video with the requested three controls below it.
        keyboard = [[
            InlineKeyboardButton("▶️ Play", callback_data=f"play:{vid}"),
            InlineKeyboardButton("❌ Cancel", callback_data="cancel"),
            InlineKeyboardButton("🏠 Home", callback_data="home")
        ]]
        await context.bot.send_video(
            chat_id=query.message.chat_id,
            video=file_id,
            caption=title,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        await query.answer("ভিডিও পাঠানো হয়েছে।")
    elif data.startswith("play:"):
        vid = int(data.split(":", 1)[1])
        with db() as conn:
            row = conn.execute("SELECT title, file_id FROM videos WHERE id = ?", (vid,)).fetchone()
        if row:
            await context.bot.send_video(
                chat_id=query.message.chat_id,
                video=row[1],
                caption=row[0],
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("▶️ Play", callback_data=f"play:{vid}"),
                    InlineKeyboardButton("❌ Cancel", callback_data="cancel"),
                    InlineKeyboardButton("🏠 Home", callback_data="home")
                ]])
            )
    elif data == "cancel":
        try:
            await query.message.delete()
        except Exception:
            await query.answer("এই ভিডিও মেসেজটি মুছতে পারিনি।", show_alert=True)

def run_bot():
    application = Application.builder().token(TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("adminhelp", help_admin))
    application.add_handler(CommandHandler("adminlist", adminlist))
    application.add_handler(CommandHandler("delete", delete_video))
    application.add_handler(MessageHandler(filters.VIDEO | filters.Document.VIDEO, receive_video))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, receive_title))
    application.add_handler(CallbackQueryHandler(buttons))
    application.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    threading.Thread(target=run_bot, daemon=True).start()
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
