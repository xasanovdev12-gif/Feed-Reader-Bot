import asyncio
import ipaddress
import json
import logging
import os
import socket
import tempfile
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import feedparser
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

TOKEN = os.getenv("BOT_TOKEN")
DATA_FILE = "feeds.json"
FETCH_TIMEOUT = 12
MAX_FEED_BYTES = 2_000_000
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def validate_feed_url(url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Faqat xavfsiz HTTPS RSS havolalariga ruxsat beriladi.")
    host = parsed.hostname.lower()
    if host in {"localhost"} or host.endswith(".localhost") or host.endswith(".local"):
        raise ValueError("Mahalliy manzilga ruxsat berilmaydi.")
    try:
        addresses = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError("RSS server manzili topilmadi.") from exc
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if not ip.is_global:
            raise ValueError("Ichki yoki maxsus IP manzillarga ruxsat berilmaydi.")
    return url


def fetch_feed(url):
    validate_feed_url(url)
    request = Request(url, headers={"User-Agent": "FeedReaderBot/1.0"})
    with urlopen(request, timeout=FETCH_TIMEOUT) as response:
        final_url = response.geturl()
        validate_feed_url(final_url)
        data = response.read(MAX_FEED_BYTES + 1)
    if len(data) > MAX_FEED_BYTES:
        raise ValueError("RSS javobi juda katta.")
    return feedparser.parse(data)


def load_data():
    if not os.path.exists(DATA_FILE):
        return {}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        logger.exception("RSS bazasini o'qib bo'lmadi")
        return {}


def save_data(data):
    directory = os.path.dirname(os.path.abspath(DATA_FILE))
    fd, temp_path = tempfile.mkstemp(prefix="feeds-", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_path, DATA_FILE)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message:
        await update.message.reply_text(
            "Salom! Feed Reader Bot saytlardagi RSS yangiliklarini kuzatadi.\n"
            "/add https://example.com/rss — RSS qo'shish\n"
            "/list — ro'yxat\n/remove 1 — o'chirish"
        )


async def add_feed(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not context.args:
        await update.message.reply_text("Havola yuboring: /add https://example.com/rss")
        return
    url = context.args[0]
    chat_id = str(update.effective_chat.id)
    await update.message.reply_text("RSS tekshirilmoqda...")
    try:
        parsed = await asyncio.to_thread(fetch_feed, url)
        if parsed.bozo or not parsed.entries:
            raise ValueError("RSS formati noto'g'ri yoki maqolalar yo'q.")
        data = load_data()
        feeds = data.setdefault(chat_id, [])
        if any(item.get("url") == url for item in feeds):
            await update.message.reply_text("Bu RSS allaqachon qo'shilgan.")
            return
        first = parsed.entries[0]
        entry_id = first.get("id") or first.get("link")
        if not entry_id:
            raise ValueError("RSS maqolasida yagona ID yoki havola yo'q.")
        feeds.append({
            "url": url,
            "title": parsed.feed.get("title", url),
            "last_entry": entry_id,
        })
        save_data(data)
        await update.message.reply_text(f"Qo'shildi: {feeds[-1]['title']}")
    except Exception as exc:
        logger.warning("RSS qo'shish xatosi: %s", exc)
        await update.message.reply_text(f"RSS qo'shib bo'lmadi: {exc}")


async def list_feeds(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_chat:
        return
    feeds = load_data().get(str(update.effective_chat.id), [])
    if not feeds:
        await update.message.reply_text("Hali RSS qo'shmagansiz.")
        return
    lines = ["Kuzatilayotgan RSS manzillar:"]
    for index, item in enumerate(feeds, start=1):
        lines.append(f"{index}. {item.get('title', item['url'])}\n{item['url']}")
    await update.message.reply_text("\n\n".join(lines))


async def remove_feed(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_chat:
        return
    try:
        index = int(context.args[0]) - 1
    except (IndexError, ValueError):
        await update.message.reply_text("Raqam kiriting: /remove 1")
        return
    data = load_data()
    chat_id = str(update.effective_chat.id)
    feeds = data.get(chat_id, [])
    if not 0 <= index < len(feeds):
        await update.message.reply_text("Bunday raqamli RSS topilmadi.")
        return
    removed = feeds.pop(index)
    save_data(data)
    await update.message.reply_text(f"O'chirildi: {removed.get('title', removed['url'])}")


async def check_updates(context: ContextTypes.DEFAULT_TYPE):
    data = load_data()
    changed = False
    for chat_id, feeds in data.items():
        for item in feeds:
            try:
                parsed = await asyncio.to_thread(fetch_feed, item["url"])
                if not parsed.entries:
                    continue
                latest = parsed.entries[0]
                latest_id = latest.get("id") or latest.get("link")
                if not latest_id or latest_id == item.get("last_entry"):
                    continue
                item["last_entry"] = latest_id
                changed = True
                title = latest.get("title", "Sarlavhasiz maqola")
                link = latest.get("link", "")
                source = parsed.feed.get("title", "RSS")
                message = f"🔔 Yangi xabar: {source}\n\n{title}\n{link}"
                await context.bot.send_message(chat_id=int(chat_id), text=message)
            except Exception:
                logger.exception("RSS yangilanishini tekshirib bo'lmadi: %s", item.get("url"))
    if changed:
        save_data(data)


async def post_init(application):
    if application.job_queue is None:
        logger.error("JobQueue mavjud emas; python-telegram-bot[job-queue] kerak.")
        return
    application.job_queue.run_repeating(check_updates, interval=600, first=10)


def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN muhiti o'zgaruvchisi topilmadi!")
    application = ApplicationBuilder().token(TOKEN).post_init(post_init).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("add", add_feed))
    application.add_handler(CommandHandler("list", list_feeds))
    application.add_handler(CommandHandler("remove", remove_feed))
    logger.info("Feed Reader Bot ishga tushdi")
    application.run_polling()


if __name__ == "__main__":
    main()
