# --- KUTUBXONALARNI IMPORT QILISH (KERAKLI ASBOBLARNI OLISH) ---
import logging  # Bot ishini nazorat qilish va xatolarni terminalda ko'rish uchun
import asyncio  # Bir vaqtning o'zida bir nechta ishni bajarish (asinxronlik) uchun
import feedparser  # Internetdagi RSS yangiliklar tasmalarini o'qib beruvchi asosiy vosita
import json  # Ma'lumotlarni faylga saqlash va u yerdan o'qib olish formatini boshqarish uchun
import os  # Kompyuter fayl tizimi bilan ishlash (fayl bor-yo'qligini bilish) uchun
from telegram import Update  # Telegramdan keladigan xabarlar va ma'lumotlar to'plami
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes  # Botni qurish va buyruqlarni boshqarish uchun

# --- LOGGING (ISH JARAYONINI QAYD ETISH) SOZLAMALARI ---
# Bu sozlama terminalda bot nima qilayotganini va qayerda xato bo'layotganini ko'rsatib turadi
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', # Vaqt, nomi, darajasi va xabar matni formati
    level=logging.INFO  # Faqat muhim ma'lumotlarni (INFO darajasida) ko'rsatish
)

# --- ASOSIY O'ZGARUVCHILAR (SOZLAMALAR) ---
# BotFather bergan maxsus bot kaliti (token)
TOKEN = '8671964262:AAG3myBCr8_vVkwJJsi8akSPM1ypVWNMeMo'
# Foydalanuvchilarning saytlari ro'yxati saqlanadigan faylning nomi
DATA_FILE = 'feeds.json'

# --- FAYL BILAN ISHLASH (BAZA) FUNKSIYALARI ---

def load_data():
    """Fayldagi JSON formatidagi ma'lumotlarni Python lug'atiga o'girib yuklaydi"""
    # Agar feeds.json fayli papkada mavjud bo'lsa
    if os.path.exists(DATA_FILE):
        try:
            # Faylni faqat o'qish ('r') va o'zbekcha harflar uchun 'utf-8' rejimida ochamiz
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                # Fayl ichidagi matnni (JSON) Python obyektiga (lug'atga) aylantiramiz
                return json.load(f)
        except (json.JSONDecodeError, Exception) as e:
            # Agar fayl ichi buzilgan bo'lsa, xatoni logga yozamiz
            logging.error(f"Ma'lumotlarni yuklashda xatolik yuz berdi: {e}")
            return {} # Xato bo'lsa bo'sh lug'at qaytaramiz
    # Fayl hali yo'q bo'lsa (birinchi marta ishlayotganda) bo'sh lug'at qaytaramiz
    return {}

def save_data(data):
    """Python lug'atidagi ma'lumotlarni JSON faylga chiroyli qilib saqlaydi"""
    try:
        # Faylni yozish ('w') rejimida ochamiz
        with open(DATA_FILE, 'w', encoding='utf-8') as f:
            # indent=4 - har bir qatorni 4 ta bo'sh joy bilan surib chiroyli yozadi
            # ensure_ascii=False - o'zbekcha harflarni (o', g') o'z holicha saqlaydi
            json.dump(data, f, indent=4, ensure_ascii=False)
    except Exception as e:
        # Faylga yozishda muammo bo'lsa, logga qayd etamiz
        logging.error(f"Ma'lumotlarni saqlashda xatolik yuz berdi: {e}")

# --- BOTNING BUYRUQLARIGA JAVOB BERUVCHI FUNKSIYALAR ---

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Foydalanuvchi botga birinchi marta kirganda yoki /start yozganda ishlaydi"""
    # Foydalanuvchiga bot imkoniyatlari haqida qisqacha ma'lumot yuboramiz
    await update.message.reply_text(
        "Salom! Men Feed Reader Botiman. Saytlardagi yangiliklarni Telegramga yuboraman.\n\n"
        "Buyruqlar ro'yxati:\n"
        "/add [havola] - Yangi RSS feed (tasma) qo'shish\n"
        "/list - Siz kuzatayotgan feedlar ro'yxati\n"
        "/remove [raqam] - Feedni o'chirish"
    )

async def add_feed(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Foydalanuvchi yangi RSS havola qo'shmoqchi bo'lganda ishlaydi"""
    # Agar foydalanuvchi /add so'zidan keyin hech narsa yozmagan bo'lsa
    if not context.args:
        await update.message.reply_text("Iltimos, havola yuboring. Masalan: /add https://kun.uz/rss")
        return

    # Foydalanuvchi yozgan birinchi so'zni (havolani) olamiz
    url = context.args[0]
    # Har bir foydalanuvchining shaxsiy Telegram ID sini matn sifatida olamiz
    chat_id = str(update.effective_chat.id)

    # Foydalanuvchiga tekshiruv boshlanganini bildiramiz
    await update.message.reply_text("Feed (tasma) tekshirilmoqda, kuting...")

    # feedparser yordamida saytning ichiga kirib, ma'lumotlarni tahlil qilamiz
    feed = feedparser.parse(url)

    # Agar havola noto'g'ri bo'lsa (bozo) yoki unda maqolalar (entries) bo'lmasa
    if feed.bozo or not feed.entries:
        await update.message.reply_text("Xato: Noto'g'ri RSS havola yoki feed ichida maqola yo'q.")
        return

    # Fayldagi barcha ma'lumotlarni lug'atga yuklaymiz
    data = load_data()

    # Agar bu foydalanuvchi botga birinchi marta sayt qo'shayotgan bo'lsa
    if chat_id not in data:
        data[chat_id] = [] # U uchun shaxsiy bo'sh ro'yxat yaratamiz

    # Foydalanuvchi bu saytni avvalroq qo'shgan-qo'shmaganini tekshiramiz
    if any(f['url'] == url for f in data[chat_id]):
        await update.message.reply_text("Bu sayt allaqachon ro'yxatingizda bor.")
        return

    # Yangi sayt ma'lumotlarini bazaga qo'shish uchun tayyorlaymiz
    data[chat_id].append({
        "url": url, # Saytning RSS manzili
        "title": feed.feed.get('title', url), # Saytning nomi (sarlavhasi)
        "last_entry": feed.entries[0].get('id') or feed.entries[0].get('link') # Eng oxirgi maqolaning unikal ID-si
    })

    # Yangilangan bazani faylga saqlab qo'yamiz
    save_data(data)
    # Foydalanuvchiga muvaffaqiyatli qo'shilganini aytamiz
    await update.message.reply_text(f"Muvaffaqiyatli qo'shildi: {feed.feed.get('title', url)}")

async def list_feeds(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Foydalanuvchi kuzatayotgan saytlarini ko'rmoqchi bo'lganda ishlaydi"""
    chat_id = str(update.effective_chat.id) # Foydalanuvchi ID-sini olamiz
    data = load_data() # Fayldagi ma'lumotlarni yuklaymiz

    # Foydalanuvchiga tegishli ro'yxatni olamiz, agar bo'lmasa bo'sh ro'yxat
    feeds = data.get(chat_id, [])
    if not feeds:
        await update.message.reply_text("Siz hali birorta ham feed qo'shmagansiz.")
        return

    # Ro'yxatni chiroyli ko'rinishga keltirib, matnga yig'amiz
    msg = "Siz kuzatayotgan saytlar ro'yxati:\n\n"
    for i, f in enumerate(feeds):
        # i+1 - tartib raqami, f['title'] - sayt nomi, f['url'] - sayt manzili
        msg += f"{i+1}. {f['title']}\nManzil: {f['url']}\n\n"

    # Tayyorlangan ro'yxatni foydalanuvchiga Telegramda yuboramiz
    await update.message.reply_text(msg)

async def remove_feed(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Foydalanuvchi ro'yxatdan biror saytni o'chirmoqchi bo'lganda ishlaydi"""
    # Foydalanuvchi raqam kiritganini tekshiramiz
    if not context.args:
        await update.message.reply_text("O'chirish uchun tartib raqamini yozing. Masalan: /remove 1")
        return

    try:
        # Kiritilgan matnni songa aylantiramiz va indeksga moslaymiz (1 -> 0)
        idx = int(context.args[0]) - 1
        chat_id = str(update.effective_chat.id)
        data = load_data()

        # Raqam ro'yxatdagi saytlar sonidan oshib ketmaganini tekshiramiz
        if chat_id in data and 0 <= idx < len(data[chat_id]):
            # pop() metodi orqali ro'yxatdan o'sha indeksdagi elementni olib tashlaymiz
            removed = data[chat_id].pop(idx)
            # O'zgarishni faylga saqlab qo'yamiz
            save_data(data)
            # Qaysi sayt o'chirilganini foydalanuvchiga bildiramiz
            await update.message.reply_text(f"Muvaffaqiyatli o'chirildi: {removed['title']}")
        else:
            await update.message.reply_text("Bunday raqamli sayt ro'yxatingizda yo'q.")
    except ValueError:
        # Agar foydalanuvchi raqam o'rniga harf yoki belgi yozsa
        await update.message.reply_text("Iltimos, faqat butun son (raqam) kiriting.")

# --- ORQA FONDA ISHLOVCHI (AVTOMATIK TEKSHIRUV) QISMI ---

async def check_updates(context: ContextTypes.DEFAULT_TYPE):
    """Har 10 daqiqada barcha saytlarni tekshirib, yangilik bo'lsa yuboradigan funksiya"""
    data = load_data() # Bazadagi barcha foydalanuvchilar va saytlarni yuklaymiz
    changed = False # Biron narsa o'zgarsa True qilamiz, keyin faylga saqlash uchun

    # Bazadagi har bir foydalanuvchi (chat_id) bo'yicha aylanamiz
    for chat_id, feeds in data.items():
        # Shu foydalanuvchi qo'shgan har bir sayt (feed_info) bo'yicha aylanamiz
        for feed_info in feeds:
            try:
                # Saytning RSS manziliga kirib, hozirgi holatini o'qiymiz
                feed = feedparser.parse(feed_info['url'])
                if not feed.entries:
                    continue # Agar saytda maqola bo'lmasa, keyingi saytga o'tamiz

                # Saytdagi eng birinchi (eng yangi) maqolani olamiz
                latest_entry = feed.entries[0]
                # Uning unikal ID raqamini yoki havolasini olamiz
                latest_id = latest_entry.get('id') or latest_entry.get('link')

                # AGAR SAYTDAGI YANGI ID BIZDA SAQLANGANIDAN FARQ QILSA (demak yangi maqola chiqibdi)
                if feed_info['last_entry'] != latest_id:
                    # Bazadagi "oxirgi ko'rilgan maqola" ID sini yangilaymiz
                    feed_info['last_entry'] = latest_id
                    changed = True # Bazada o'zgarish bo'lganini belgilaymiz

                    # Yangi maqola ma'lumotlarini ajratib olamiz
                    title = latest_entry.get('title', 'Sarlavhasiz maqola') # Sarlavha
                    link = latest_entry.get('link', '') # Maqolaga havola
                    source = feed.feed.get('title', 'Noma\'lum manba') # Sayt nomi

                    # Foydalanuvchiga yuboriladigan chiroyli matn tayyorlaymiz
                    text = f"🔔 *Yangi xabar chiqdi:* {source}\n\n"
                    text += f"📌 *Sarlavha:* {title}\n\n"
                    text += f"🔗 [Batafsil o'qish uchun bu yerni bosing]({link})"

                    # Telegram orqali xabarni yuboramiz (Markdown rejimi chiroyli ko'rsatadi)
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text=text,
                        parse_mode='Markdown'
                    )
            except Exception as e:
                # Agar biror saytni o'qishda internet yoki boshqa xato bo'lsa, logga yozamiz
                logging.error(f"Xatolik yuz berdi ({feed_info['url']}): {e}")

    # Agar biron bir foydalanuvchida yangi maqola topilgan bo'lsa, bazani faylga qayta saqlaymiz
    if changed:
        save_data(data)

# --- DASTURNI ASOSIY ISHGA TUSHIRISH QISMI ---

if __name__ == '__main__':
    # Telegram bot dasturini (Application) token orqali quramiz
    app = ApplicationBuilder().token(TOKEN).build()

    # Botga foydalanuvchi yuborishi mumkin bo'lgan buyruqlarni ro'yxatdan o'tkazamiz
    app.add_handler(CommandHandler("start", start)) # /start buyrug'i uchun
    app.add_handler(CommandHandler("add", add_feed)) # /add buyrug'i uchun
    app.add_handler(CommandHandler("list", list_feeds)) # /list buyrug'i uchun
    app.add_handler(CommandHandler("remove", remove_feed)) # /remove buyrug'i uchun

    # Bot orqa fonda avtomatik ish bajarishi uchun JobQueue (vazifalar navbati) dan foydalanamiz
    job_queue = app.job_queue
    if job_queue:
        # check_updates funksiyasini har 600 soniyada (10 daqiqa) takrorlashni buyuramiz
        # first=10 - bot yongandan 10 soniya o'tib birinchi tekshiruvni boshlaydi
        job_queue.run_repeating(check_updates, interval=600, first=10)
    else:
        # Agar kutubxonaning JobQueue qismi o'rnatilmagan bo'lsa, ogohlantirish beradi
        logging.warning("JobQueue ishga tushmadi. 'python-telegram-bot[job-queue]' o'rnatilganini tekshiring.")

    # Terminalga bot tayyorligini yozib chiqaramiz
    print("Bot muvaffaqiyatli ishga tushdi va xabarlarni kutmoqda...")

    # Botni yangi xabarlarni tekshirish (polling) rejimida to'xtovsiz ishga tushiramiz
    app.run_polling()
