"""JOAD Bot: Telegram media downloader in the style of @instadowbot / @vksbot.

Send a link, get a preview card with metadata, pick a quality, get the file.
Repeat links are answered instantly from the Telegram file_id cache.
"""
import asyncio
import html
import logging
import os
import secrets
import shutil
import time
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (CallbackQuery, FSInputFile, InlineKeyboardButton,
                           InlineKeyboardMarkup, Message)

from config import Config
from db import DB
from downloader import (MediaInfo, detect_platform, download, download_photos,
                        extract_url, is_safe_url, normalize_url, probe)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("joadbot")

cfg = Config()
db = DB(cfg.db_path)
semaphore = asyncio.Semaphore(cfg.concurrency)
pending: dict[str, tuple[MediaInfo, float]] = {}   # token -> (info, expiry)
active_users: set[int] = set()

PLATFORM_LINES = [
    ("▶️", "YouTube"), ("📸", "Instagram"), ("🎵", "TikTok"),
    ("📌", "Pinterest"), ("👻", "Snapchat"), ("💖", "Likee"),
    ("🔵", "VK"), ("📘", "Facebook"), ("🧵", "Threads"), ("🎧", "Music"),
]

START_TEXT = (
    "سلام 👋\n\n"
    "می‌تونم در دانلود ویدیوها و تصاویر کمکت کنم از:\n\n"
    + "\n".join(f"{icon} {name}" for icon, name in PLATFORM_LINES)
    + "\n\n• برای دانلود، لینک ویدیو یا تصویر رو برام ارسال کن 📥\n"
      "• برای موزیک، اسم آهنگ رو بفرست یا بنویس: موزیک اسم آهنگ\n\n"
      "(ربات در گروه‌ها نیز کار می‌کند. اگر می‌خوای در گروه استفاده کنی، دکمه زیر رو فشار بده 👇)"
)


def fmt_duration(sec: int | None) -> str:
    if not sec:
        return ""
    sec = int(sec)
    return f"{sec // 3600}:{(sec % 3600) // 60:02d}:{sec % 60:02d}" if sec >= 3600 \
        else f"{sec // 60}:{sec % 60:02d}"


def fmt_count(n: int | None) -> str:
    return f"{n:,}" if n else ""


def preview_text(info: MediaInfo) -> str:
    lines = [f"🎬 <b>{html.escape(info.title)}</b>"]
    if info.uploader:
        handle = f" @{html.escape(info.uploader_id)}" if info.uploader_id else ""
        lines.append(f"👤 {html.escape(info.uploader)}{handle}")
    meta = []
    if info.duration:
        meta.append(f"⏱ {fmt_duration(info.duration)}")
    if info.view_count:
        meta.append(f"👁 {fmt_count(info.view_count)}")
    if info.like_count:
        meta.append(f"👍 {fmt_count(info.like_count)}")
    if info.comment_count:
        meta.append(f"💬 {fmt_count(info.comment_count)}")
    if meta:
        lines.append(" | ".join(meta))
    if info.categories:
        lines.append(f"🏷 {html.escape(info.categories[0])}")
    if info.upload_date:
        lines.append(f"📅 {info.upload_date}")
    lines.append("")
    for f in info.formats:
        size = f" - {f.size_mb}MB" if f.size_mb else ""
        lines.append(f"✅ {f.label}{size}")
    lines.append("\n⬇️ فرمت‌ها برای دانلود")
    return "\n".join(lines)


def preview_keyboard(token: str, info: MediaInfo) -> InlineKeyboardMarkup:
    rows = []
    for f in info.formats:
        icon = "🎧" if f.quality == "mp3" else "🎬"
        rows.append([InlineKeyboardButton(
            text=f"{icon} {f.label}", callback_data=f"dl:{token}:{f.quality}")])
    rows.append([
        InlineKeyboardButton(text="🖼", callback_data=f"thumb:{token}"),
        InlineKeyboardButton(text="📝", callback_data=f"desc:{token}"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def group_keyboard(bot_username: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="➕ افزودن به گروه",
            url=f"https://t.me/{bot_username}?startgroup=true"),
    ]])


async def send_cached(message: Message, row, title: str) -> bool:
    try:
        if row["kind"] == "audio":
            await message.answer_audio(row["file_id"], caption=html.escape(title))
        elif row["kind"] == "photo":
            await message.answer_photo(row["file_id"], caption=html.escape(title))
        else:
            await message.answer_video(row["file_id"], caption=html.escape(title),
                                       supports_streaming=True)
        return True
    except Exception:
        log.exception("cached file_id failed")
        return False


async def deliver(bot: Bot, chat_id: int, reply_to: int, user_id: int,
                  info: MediaInfo, quality: str) -> None:
    status = await bot.send_message(chat_id, "⏳ در صف دانلود...", reply_to_message_id=reply_to)
    work = cfg.download_dir / secrets.token_hex(6)
    try:
        async with semaphore:
            await status.edit_text("📥 در حال دانلود...")
            path = await asyncio.to_thread(download, cfg, info.url, quality, work)
        size_mb = path.stat().st_size / 1024 / 1024
        if size_mb > cfg.max_file_mb:
            await status.edit_text(
                f"❌ حجم فایل {size_mb:.0f} مگابایته و از سقف {cfg.max_file_mb} مگابایت بات بیشتره. "
                "کیفیت پایین‌تر رو انتخاب کن.")
            return
        await status.edit_text("📤 در حال ارسال...")
        caption = html.escape(info.title)
        if quality == "mp3":
            sent = await bot.send_audio(chat_id, FSInputFile(path), caption=caption,
                                        title=info.title[:64], performer=info.uploader[:64] or None,
                                        reply_to_message_id=reply_to)
            file_id, kind = sent.audio.file_id, "audio"
        else:
            sent = await bot.send_video(chat_id, FSInputFile(path), caption=caption,
                                        supports_streaming=True,
                                        duration=int(info.duration) if info.duration else None,
                                        reply_to_message_id=reply_to)
            file_id, kind = sent.video.file_id, "video"
        db.cache_put(info.url, quality, file_id, kind, info.title)
        db.bump_user(user_id)
        await status.delete()
    except Exception as e:
        log.exception("download failed")
        await status.edit_text(friendly_error(e))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def friendly_error(e: Exception) -> str:
    text = str(e).lower()
    if "sign in to confirm" in text or "not a bot" in text:
        return ("❌ یوتیوب سرور رو ربات تشخیص داده. مدیر بات باید کوکی یوتیوب "
                "(YTDLP_COOKIES_FILE) تنظیم کنه.")
    if "drm" in text:
        return "❌ این ویدیو قفل DRM داره و قابل دانلود نیست."
    if "login required" in text or "private" in text:
        return "❌ این محتوا خصوصیه یا نیاز به ورود داره و قابل دانلود نیست."
    if "max-filesize" in text or "file is larger" in text:
        return "❌ حجم فایل از سقف مجاز بیشتره. کیفیت پایین‌تر رو انتخاب کن."
    if "unsupported url" in text:
        return "❌ این لینک پشتیبانی نمی‌شه."
    return "❌ دانلود نشد. لینک رو بررسی کن یا کمی بعد دوباره تلاش کن."


def main() -> None:
    if not cfg.bot_token:
        raise SystemExit("BOT_TOKEN is not set. Copy .env.example to .env and fill it in.")
    proxy = os.getenv("TELEGRAM_PROXY") or os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")
    session = AiohttpSession(proxy=proxy) if proxy else None
    bot = Bot(cfg.bot_token, session=session,
              default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()

    @dp.message(CommandStart())
    async def start(message: Message):
        db.touch_user(message.from_user.id)
        me = await bot.me()
        await message.answer(START_TEXT, reply_markup=group_keyboard(me.username))

    @dp.message(Command("help"))
    async def help_cmd(message: Message):
        await message.answer(
            "فقط لینک رو بفرست تا کارت پیش‌نمایش و دکمه‌های کیفیت رو ببینی.\n"
            "برای موزیک: <code>موزیک اسم آهنگ</code>\n"
            "لینک تکراری فوری از کش ارسال می‌شه.")

    @dp.message(Command("stats"))
    async def stats_cmd(message: Message):
        if cfg.admin_ids and message.from_user.id not in cfg.admin_ids:
            return
        s = db.stats()
        await message.answer(
            f"👥 کاربران: {s['users']}\n📥 دانلودها: {s['downloads']}\n"
            f"🗄 کش: {s['cached']} فایل، {s['cache_hits']} ارسال فوری")


    @dp.message(Command("diag"))
    async def diag_cmd(message: Message):
        import hashlib, socket
        from downloader import _cookies_path
        parts = [len(os.getenv(f"YTDLP_COOKIES_B64_{i}", "")) for i in range(1, 5)]
        path = _cookies_path(cfg)
        info = "none"
        if path and Path(path).is_file():
            data = Path(path).read_bytes()
            info = f"{len(data)}B lines={data.count(bytes([10]))} sha={hashlib.sha256(data).hexdigest()[:12]}"
        pot = "down"
        try:
            with socket.create_connection(("127.0.0.1", 4416), timeout=2):
                pot = "up"
        except OSError:
            pass
        warp = "off"
        proxy = os.getenv("YTDLP_PROXY", "")
        if proxy:
            try:
                import urllib.request
                from socks import socksocket, SOCKS5
                import socket as _s
                _orig = _s.socket
                class _S(socksocket):
                    def __init__(self, *a, **k):
                        super().__init__(*a, **k)
                        self.set_proxy(SOCKS5, "127.0.0.1", 1080)
                        self.settimeout(10)
                _s.socket = _S
                try:
                    trace = urllib.request.urlopen("https://www.cloudflare.com/cdn-cgi/trace", timeout=10).read().decode()
                    warp = [l for l in trace.splitlines() if l.startswith(("ip=", "warp="))]
                    warp = " ".join(warp)
                finally:
                    _s.socket = _orig
            except Exception as e:
                warp = f"err {type(e).__name__}"
        await message.answer(f"parts={parts}\ncookies={info}\npot={pot}\nwarp={warp}")

    @dp.message(F.text)
    async def handle_text(message: Message):
        text = message.text.strip()
        url = extract_url(text)
        if not url:
            if text.startswith(("موزیک ", "music ")):
                query = text.split(" ", 1)[1].strip()
                url = f"ytsearch1:{query}"
            elif message.chat.type == "private":
                await message.answer("لینک ویدیو یا تصویر رو بفرست 📥")
                return
            else:
                return
        if url.startswith("http"):
            if not is_safe_url(url):
                await message.answer("❌ این لینک معتبر نیست.")
                return
            url = normalize_url(url)
        if message.from_user.id in active_users:
            await message.answer("⏳ یه دانلود در حال انجامه؛ صبر کن تموم بشه.")
            return
        db.touch_user(message.from_user.id)
        status = await message.answer("🔎 در حال بررسی لینک...")
        try:
            info = await asyncio.to_thread(probe, cfg, url)
        except Exception as e:
            log.exception("probe failed")
            # Photo posts (Instagram/Pinterest) often fail in yt-dlp: try gallery-dl.
            if detect_platform(url) in ("instagram", "pinterest", "threads", "facebook"):
                await status.edit_text("📥 در حال دانلود تصاویر...")
                work = cfg.download_dir / secrets.token_hex(6)
                try:
                    files = await asyncio.to_thread(download_photos, cfg, url, work)
                    for f in files:
                        if f.suffix.lower() == ".mp4":
                            await message.answer_video(FSInputFile(f), supports_streaming=True)
                        else:
                            await message.answer_photo(FSInputFile(f))
                    db.bump_user(message.from_user.id)
                    await status.delete()
                except Exception:
                    log.exception("gallery-dl failed")
                    await status.edit_text(friendly_error(e))
                finally:
                    shutil.rmtree(work, ignore_errors=True)
                return
            await status.edit_text(friendly_error(e))
            return
        if info.duration and info.duration > cfg.max_duration_sec:
            await status.edit_text(
                f"❌ مدت ویدیو {fmt_duration(info.duration)} ـه و از سقف "
                f"{fmt_duration(cfg.max_duration_sec)} بیشتره.")
            return
        token = secrets.token_urlsafe(8)
        pending[token] = (info, time.time() + 3600)
        for key in [k for k, (_, exp) in pending.items() if exp < time.time()]:
            pending.pop(key, None)
        await status.delete()
        if info.thumbnail:
            await message.answer_photo(info.thumbnail, caption=preview_text(info),
                                       reply_markup=preview_keyboard(token, info))
        else:
            await message.answer(preview_text(info),
                                 reply_markup=preview_keyboard(token, info))

    @dp.callback_query(F.data.startswith("dl:"))
    async def on_download(callback: CallbackQuery):
        _, token, quality = callback.data.split(":", 2)
        entry = pending.get(token)
        if not entry or entry[1] < time.time():
            await callback.answer("این لینک منقضی شده؛ دوباره بفرستش.", show_alert=True)
            return
        info = entry[0]
        await callback.answer()
        row = db.cache_get(info.url, quality)
        if row and await send_cached(callback.message, row, info.title):
            db.bump_user(callback.from_user.id)
            return
        if callback.from_user.id in active_users:
            await callback.message.answer("⏳ یه دانلود در حال انجامه؛ صبر کن تموم بشه.")
            return
        active_users.add(callback.from_user.id)
        try:
            await deliver(bot, callback.message.chat.id, callback.message.message_id,
                          callback.from_user.id, info, quality)
        finally:
            active_users.discard(callback.from_user.id)

    @dp.callback_query(F.data.startswith("thumb:"))
    async def on_thumb(callback: CallbackQuery):
        entry = pending.get(callback.data.split(":", 1)[1])
        if not entry:
            await callback.answer("منقضی شده.", show_alert=True)
            return
        await callback.answer()
        if entry[0].thumbnail:
            await callback.message.answer_photo(entry[0].thumbnail,
                                                caption="🖼 تصویر بندانگشتی")

    @dp.callback_query(F.data.startswith("desc:"))
    async def on_desc(callback: CallbackQuery):
        entry = pending.get(callback.data.split(":", 1)[1])
        if not entry:
            await callback.answer("منقضی شده.", show_alert=True)
            return
        await callback.answer()
        await callback.message.answer(
            html.escape(entry[0].description) or "توضیحی نداره.")

    async def run():
        # bgutil POT sidecar: YouTube 403s some formats without a PO token.
        pot = Path(__file__).parent / "vendor" / "bgutil-pot"
        if pot.is_file():
            import subprocess
            subprocess.Popen([str(pot), "server", "--host", "127.0.0.1",
                              "--port", "4416"], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        me = await bot.me()
        log.info("starting @%s", me.username)
        await dp.start_polling(bot)

    asyncio.run(run())


if __name__ == "__main__":
    main()
