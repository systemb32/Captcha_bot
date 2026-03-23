import asyncio
import random
import logging
import os
import sqlite3
from io import BytesIO
from pathlib import Path
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ChatPermissions
from telegram.ext import (
    Application, ChatMemberHandler, CallbackQueryHandler,
    CommandHandler, MessageHandler, ContextTypes, filters,
)

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    PILLOW_AVAILABLE = True
except ImportError:
    PILLOW_AVAILABLE = False

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN не задан — создай файл .env с BOT_TOKEN=<токен>")

DB_PATH = Path(__file__).parent / "captcha_bot.db"

ALL_CAPTCHA_TYPES = ["math", "even_odd", "emoji_count", "sequence", "color"]
if PILLOW_AVAILABLE:
    ALL_CAPTCHA_TYPES.append("image")

# ── Переводы ──────────────────────────────────────────────────────────
TEXTS = {
    "ru": {
        "solve": "{name}, реши задачу чтобы войти:",
        "timer": "⏱ {timeout} сек · попыток: {remaining}",
        "correct": "✅ Верно!",
        "wrong": "❌ Неверно! Осталось попыток: {remaining}",
        "wrong_last": "❌ Неверно!",
        "welcome_default": "{name} прошёл капчу. Добро пожаловать! ✅",
        "kicked_timeout": "⏰ Время вышло — пользователь не прошёл капчу и был кикнут.",
        "kicked_fail": "{name} не прошёл капчу и был кикнут. ❌",
        "not_your": "Это не твоя капча!",
        "math": "Сколько будет {a} {op} {b}?",
        "even_odd": "Число {n} — чётное или нечётное?",
        "even": "Чётное",
        "odd": "Нечётное",
        "emoji_count": "Сколько {emoji}?\n\n{emojis}",
        "sequence": "Следующее число в ряду:\n{seq}, ?",
        "color": "Какого цвета {emoji}?",
        "color_red": "Красный",
        "color_yellow": "Жёлтый",
        "color_green": "Зелёный",
        "color_blue": "Синий",
        "color_orange": "Оранжевый",
        "color_purple": "Фиолетовый",
        "image_captcha": "Какое число на картинке?",
        "settings_title": "⚙️ Настройки чата",
        "settings_timeout": "Таймаут: {timeout} сек",
        "settings_attempts": "Попытки: {attempts}",
        "settings_welcome": "Приветствие: {welcome}",
        "settings_whitelist": "Белый список: {count} чел.",
        "settings_captcha_types": "Типы капчи: {types}",
        "settings_log_channel": "Лог-канал: {channel}",
        "settings_lang": "Язык чата: {lang}",
        "settings_dm_captcha": "Капча в ЛС: {status}",
        "timeout_set": "✅ Таймаут установлен: {timeout} сек",
        "attempts_set": "✅ Попытки установлены: {attempts}",
        "welcome_set": "✅ Приветствие установлено",
        "welcome_reset": "✅ Приветствие сброшено на стандартное",
        "not_admin": "⛔ Эта команда только для админов.",
        "usage_timeout": "Использование: /timeout <секунды>\nПример: /timeout 90",
        "usage_attempts": "Использование: /attempts <число>\nПример: /attempts 3",
        "usage_welcome": "Использование: /welcome <текст>\nИспользуй {name} для имени.\n/welcome reset — сбросить",
        "stats_title": "📊 Статистика чата",
        "stats_passed": "✅ Прошли капчу: {passed}",
        "stats_failed": "❌ Провалили: {failed}",
        "stats_timeout": "⏰ Таймаут: {timed_out}",
        "stats_whitelisted": "📋 В белом списке: {whitelisted}",
        "stats_rate": "📈 Процент прохождения: {rate}%",
        "stats_reset_done": "📊 Статистика сброшена.",
        "dm_start": "Привет! Это Капча бот — добавь меня в группу и я буду впускать туда только реальных людей!",
        "whitelist_skip": "{name} в белом списке — капча не нужна. 👋",
        "whitelist_added": "✅ Пользователь {user} добавлен в белый список.",
        "whitelist_removed": "✅ Пользователь {user} удалён из белого списка.",
        "whitelist_not_found": "⚠️ Пользователь не найден в белом списке.",
        "whitelist_list": "📋 Белый список ({count}):\n{users}",
        "whitelist_empty": "📋 Белый список пуст.",
        "usage_whitelist": (
            "Использование:\n"
            "/whitelist add <user_id> — добавить\n"
            "/whitelist remove <user_id> — удалить\n"
            "/whitelist list — показать список\n\n"
            "Можно ответить на сообщение пользователя вместо ID."
        ),
        "captcha_types_set": "✅ Типы капчи: {types}",
        "captcha_types_current": "Текущие типы капчи: {types}\nДоступные: {available}",
        "usage_captcha_types": (
            "Использование: /captcha_types <типы через запятую>\n"
            "Пример: /captcha_types math,color,sequence\n"
            "/captcha_types reset — сбросить на все\n\n"
            "Доступные: {available}"
        ),
        "captcha_types_invalid": "⚠️ Неизвестные типы: {invalid}\nДоступные: {available}",
        "log_set": "✅ Лог-канал установлен: {channel}",
        "log_reset": "✅ Лог-канал отключён.",
        "usage_setlog": "Использование:\n/setlog <ID канала или @username>\n/setlog reset — отключить",
        "log_passed": "✅ {name} (ID: {user_id}) прошёл капчу в чате «{chat}».",
        "log_failed": "❌ {name} (ID: {user_id}) провалил капчу в чате «{chat}».",
        "log_timeout": "⏰ {name} (ID: {user_id}) — таймаут в чате «{chat}».",
        "log_whitelist_skip": "👋 {name} (ID: {user_id}) пропущен по белому списку в чате «{chat}».",
        "lang_set": "✅ Язык чата: {lang}",
        "lang_reset": "✅ Язык сброшен на автоопределение.",
        "usage_lang": "Использование: /lang <ru|en>\n/lang reset — автоопределение",
        "dm_sent": "✉️ {name}, капча отправлена в личные сообщения бота.",
        "test_captcha_title": "🧪 Тест капчи (тип: {kind})",
        "test_answer": "Правильный ответ: {answer}",
        "test_not_group": "Эта команда работает только в группе.",
        "banned": "🚫 {name} забанен.",
        "unbanned": "✅ {name} разбанен.",
        "usage_ban": "Ответьте на сообщение пользователя командой /ban\nИли: /ban <user_id>",
        "usage_unban": "Ответьте на сообщение командой /unban\nИли: /unban <user_id>",
        "ban_failed": "⚠️ Не удалось забанить.",
        "unban_failed": "⚠️ Не удалось разбанить.",
    },
    "en": {
        "solve": "{name}, solve the puzzle to join:",
        "timer": "⏱ {timeout} sec · attempts: {remaining}",
        "correct": "✅ Correct!",
        "wrong": "❌ Wrong! Attempts left: {remaining}",
        "wrong_last": "❌ Wrong!",
        "welcome_default": "{name} passed the captcha. Welcome! ✅",
        "kicked_timeout": "⏰ Time's up — user didn't pass the captcha and was kicked.",
        "kicked_fail": "{name} failed the captcha and was kicked. ❌",
        "not_your": "This is not your captcha!",
        "math": "What is {a} {op} {b}?",
        "even_odd": "Is {n} even or odd?",
        "even": "Even",
        "odd": "Odd",
        "emoji_count": "How many {emoji}?\n\n{emojis}",
        "sequence": "Next number in sequence:\n{seq}, ?",
        "color": "What color is {emoji}?",
        "color_red": "Red",
        "color_yellow": "Yellow",
        "color_green": "Green",
        "color_blue": "Blue",
        "color_orange": "Orange",
        "color_purple": "Purple",
        "image_captcha": "What number is in the image?",
        "settings_title": "⚙️ Chat settings",
        "settings_timeout": "Timeout: {timeout} sec",
        "settings_attempts": "Attempts: {attempts}",
        "settings_welcome": "Welcome: {welcome}",
        "settings_whitelist": "Whitelist: {count} users",
        "settings_captcha_types": "Captcha types: {types}",
        "settings_log_channel": "Log channel: {channel}",
        "settings_lang": "Chat language: {lang}",
        "settings_dm_captcha": "DM captcha: {status}",
        "timeout_set": "✅ Timeout set: {timeout} sec",
        "attempts_set": "✅ Attempts set: {attempts}",
        "welcome_set": "✅ Welcome message set",
        "welcome_reset": "✅ Welcome message reset to default",
        "not_admin": "⛔ This command is for admins only.",
        "usage_timeout": "Usage: /timeout <seconds>\nExample: /timeout 90",
        "usage_attempts": "Usage: /attempts <number>\nExample: /attempts 3",
        "usage_welcome": "Usage: /welcome <text>\nUse {name} for username.\n/welcome reset — reset to default",
        "stats_title": "📊 Chat statistics",
        "stats_passed": "✅ Passed captcha: {passed}",
        "stats_failed": "❌ Failed: {failed}",
        "stats_timeout": "⏰ Timed out: {timed_out}",
        "stats_whitelisted": "📋 Whitelisted: {whitelisted}",
        "stats_rate": "📈 Pass rate: {rate}%",
        "stats_reset_done": "📊 Statistics have been reset.",
        "dm_start": "Hi! I'm a Captcha bot — add me to a group and I'll only let real people in!",
        "whitelist_skip": "{name} is whitelisted — no captcha needed. 👋",
        "whitelist_added": "✅ User {user} added to whitelist.",
        "whitelist_removed": "✅ User {user} removed from whitelist.",
        "whitelist_not_found": "⚠️ User not found in whitelist.",
        "whitelist_list": "📋 Whitelist ({count}):\n{users}",
        "whitelist_empty": "📋 Whitelist is empty.",
        "usage_whitelist": (
            "Usage:\n"
            "/whitelist add <user_id> — add\n"
            "/whitelist remove <user_id> — remove\n"
            "/whitelist list — show list\n\n"
            "You can reply to a user's message instead of ID."
        ),
        "captcha_types_set": "✅ Captcha types: {types}",
        "captcha_types_current": "Current captcha types: {types}\nAvailable: {available}",
        "usage_captcha_types": (
            "Usage: /captcha_types <comma-separated types>\n"
            "Example: /captcha_types math,color,sequence\n"
            "/captcha_types reset — reset to all\n\n"
            "Available: {available}"
        ),
        "captcha_types_invalid": "⚠️ Unknown types: {invalid}\nAvailable: {available}",
        "log_set": "✅ Log channel set: {channel}",
        "log_reset": "✅ Log channel disabled.",
        "usage_setlog": "Usage:\n/setlog <channel ID or @username>\n/setlog reset — disable",
        "log_passed": "✅ {name} (ID: {user_id}) passed captcha in \"{chat}\".",
        "log_failed": "❌ {name} (ID: {user_id}) failed captcha in \"{chat}\".",
        "log_timeout": "⏰ {name} (ID: {user_id}) — captcha timeout in \"{chat}\".",
        "log_whitelist_skip": "👋 {name} (ID: {user_id}) skipped via whitelist in \"{chat}\".",
        "lang_set": "✅ Chat language: {lang}",
        "lang_reset": "✅ Language reset to auto-detect.",
        "usage_lang": "Usage: /lang <ru|en>\n/lang reset — auto-detect",
        "dm_sent": "✉️ {name}, captcha sent to bot's DM.",
        "test_captcha_title": "🧪 Test captcha (type: {kind})",
        "test_answer": "Correct answer: {answer}",
        "test_not_group": "This command only works in a group.",
        "banned": "🚫 {name} banned.",
        "unbanned": "✅ {name} unbanned.",
        "usage_ban": "Reply to a user's message with /ban\nOr: /ban <user_id>",
        "usage_unban": "Reply to a message with /unban\nOr: /unban <user_id>",
        "ban_failed": "⚠️ Failed to ban.",
        "unban_failed": "⚠️ Failed to unban.",
    },
}


def get_lang(user):
    code = getattr(user, "language_code", None) or ""
    return "ru" if code.startswith("ru") else "en"


def get_chat_lang(chat_id, user=None):
    """Язык чата: если задан в настройках — берём его, иначе по языку пользователя."""
    settings = get_settings(chat_id)
    if settings.get("lang"):
        return settings["lang"]
    if user:
        return get_lang(user)
    return "en"


def t(lang, key, **kwargs):
    text = TEXTS.get(lang, TEXTS["en"]).get(key, TEXTS["en"].get(key, key))
    if kwargs:
        text = text.format(**kwargs)
    return text


# ── База данных ───────────────────────────────────────────────────────
VALID_SETTINGS = {
    "timeout", "max_attempts", "welcome_message",
    "captcha_types", "log_channel", "lang", "dm_captcha",
}
VALID_STATS = {"passed", "failed", "timed_out"}


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS settings (
            chat_id INTEGER PRIMARY KEY,
            timeout INTEGER DEFAULT 60,
            max_attempts INTEGER DEFAULT 2,
            welcome_message TEXT DEFAULT NULL
        );
        CREATE TABLE IF NOT EXISTS whitelist (
            chat_id INTEGER,
            user_id INTEGER,
            PRIMARY KEY (chat_id, user_id)
        );
        CREATE TABLE IF NOT EXISTS stats (
            chat_id INTEGER PRIMARY KEY,
            passed INTEGER DEFAULT 0,
            failed INTEGER DEFAULT 0,
            timed_out INTEGER DEFAULT 0
        );
    """)
    for col in ("captcha_types TEXT DEFAULT NULL",
                "log_channel TEXT DEFAULT NULL",
                "lang TEXT DEFAULT NULL",
                "dm_captcha INTEGER DEFAULT 0"):
        try:
            conn.execute(f"ALTER TABLE settings ADD COLUMN {col}")
        except sqlite3.OperationalError:
            pass
    conn.commit()
    conn.close()


def get_settings(chat_id):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT timeout, max_attempts, welcome_message, "
        "captcha_types, log_channel, lang, dm_captcha "
        "FROM settings WHERE chat_id = ?",
        (chat_id,),
    ).fetchone()
    conn.close()
    if row:
        return {
            "timeout": row[0], "max_attempts": row[1],
            "welcome_message": row[2], "captcha_types": row[3],
            "log_channel": row[4], "lang": row[5],
            "dm_captcha": row[6] or 0,
        }
    return {
        "timeout": 60, "max_attempts": 2, "welcome_message": None,
        "captcha_types": None, "log_channel": None, "lang": None,
        "dm_captcha": 0,
    }


def set_setting(chat_id, **kwargs):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO settings (chat_id) VALUES (?) ON CONFLICT(chat_id) DO NOTHING",
        (chat_id,),
    )
    for key, value in kwargs.items():
        if key not in VALID_SETTINGS:
            continue
        conn.execute(f"UPDATE settings SET {key} = ? WHERE chat_id = ?", (value, chat_id))
    conn.commit()
    conn.close()


def add_to_whitelist(chat_id, user_id):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT OR IGNORE INTO whitelist (chat_id, user_id) VALUES (?, ?)",
        (chat_id, user_id),
    )
    conn.commit()
    conn.close()


def remove_from_whitelist(chat_id, user_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.execute(
        "DELETE FROM whitelist WHERE chat_id = ? AND user_id = ?",
        (chat_id, user_id),
    )
    conn.commit()
    deleted = cursor.rowcount > 0
    conn.close()
    return deleted


def is_whitelisted(chat_id, user_id):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT 1 FROM whitelist WHERE chat_id = ? AND user_id = ?",
        (chat_id, user_id),
    ).fetchone()
    conn.close()
    return row is not None


def whitelist_count(chat_id):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT COUNT(*) FROM whitelist WHERE chat_id = ?", (chat_id,),
    ).fetchone()
    conn.close()
    return row[0]


def get_whitelist_users(chat_id):
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT user_id FROM whitelist WHERE chat_id = ?", (chat_id,),
    ).fetchall()
    conn.close()
    return [row[0] for row in rows]


def increment_stat(chat_id, field):
    if field not in VALID_STATS:
        return
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO stats (chat_id) VALUES (?) ON CONFLICT(chat_id) DO NOTHING",
        (chat_id,),
    )
    conn.execute(f"UPDATE stats SET {field} = {field} + 1 WHERE chat_id = ?", (chat_id,))
    conn.commit()
    conn.close()


def get_stats(chat_id):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT passed, failed, timed_out FROM stats WHERE chat_id = ?", (chat_id,),
    ).fetchone()
    conn.close()
    if row:
        return {"passed": row[0], "failed": row[1], "timed_out": row[2]}
    return {"passed": 0, "failed": 0, "timed_out": 0}


def reset_stats(chat_id):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "UPDATE stats SET passed = 0, failed = 0, timed_out = 0 WHERE chat_id = ?",
        (chat_id,),
    )
    conn.commit()
    conn.close()


# ── Проверка админа ──────────────────────────────────────────────────
async def is_admin(chat_id, user_id, bot):
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in ("administrator", "creator")
    except Exception:
        return False


# ── Лог-канал ────────────────────────────────────────────────────────
async def send_log(chat_id, text, ctx):
    settings = get_settings(chat_id)
    log_channel = settings.get("log_channel")
    if not log_channel:
        return
    try:
        try:
            target = int(log_channel)
        except ValueError:
            target = log_channel
        await ctx.bot.send_message(target, text)
    except Exception as e:
        logger.warning("Не удалось отправить лог в %s: %s", log_channel, e)


# ── Картиночная капча (Pillow) ───────────────────────────────────────
def _get_font(size=40):
    if not PILLOW_AVAILABLE:
        return None
    for name in ("arial.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf",
                 "LiberationSans-Bold.ttf", "FreeSansBold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    for path in ("C:/Windows/Fonts/arial.ttf",
                 "C:/Windows/Fonts/arialbd.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def generate_captcha_image(text):
    if not PILLOW_AVAILABLE:
        return None
    width, height = 250, 80
    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = _get_font(40)

    # Фоновые линии
    for _ in range(6):
        x1, y1 = random.randint(0, width), random.randint(0, height)
        x2, y2 = random.randint(0, width), random.randint(0, height)
        color = (random.randint(150, 220), random.randint(150, 220), random.randint(150, 220))
        draw.line([(x1, y1), (x2, y2)], fill=color, width=2)

    # Символы с поворотом
    x_offset = 15
    for char in text:
        char_img = Image.new("RGBA", (50, 60), (255, 255, 255, 0))
        char_draw = ImageDraw.Draw(char_img)
        color = (random.randint(0, 80), random.randint(0, 80), random.randint(0, 120))
        char_draw.text((5, 5), char, font=font, fill=color)
        angle = random.randint(-20, 20)
        char_img = char_img.rotate(angle, expand=True, fillcolor=(255, 255, 255, 0))
        y_offset = random.randint(2, 15)
        img.paste(char_img, (x_offset, y_offset), char_img)
        x_offset += random.randint(38, 48)

    # Шумовые точки
    for _ in range(200):
        x, y = random.randint(0, width - 1), random.randint(0, height - 1)
        color = (random.randint(100, 200), random.randint(100, 200), random.randint(100, 200))
        draw.point((x, y), fill=color)

    img = img.filter(ImageFilter.GaussianBlur(radius=0.8))

    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


# ── Генерация капчи ──────────────────────────────────────────────────
pending = {}          # chat_id -> {user_id -> data}
dm_reverse = {}       # user_id -> chat_id  (обратный маппинг для ЛС-капчи)
test_captcha = {}     # (chat_id, message_id) -> {"answer", "user_id"}

COLOR_MAP = {
    "🍎": "color_red",   "🍋": "color_yellow", "🍀": "color_green",
    "🔵": "color_blue",  "🍊": "color_orange",  "🍇": "color_purple",
}


def make_captcha(lang, allowed_types=None):
    """Возвращает (question, options, answer, image_or_None, kind)."""
    if allowed_types is None:
        allowed_types = list(ALL_CAPTCHA_TYPES)
    if not PILLOW_AVAILABLE:
        allowed_types = [ct for ct in allowed_types if ct != "image"]
    if not allowed_types:
        allowed_types = [ct for ct in ALL_CAPTCHA_TYPES if ct != "image"] or ["math"]

    kind = random.choice(allowed_types)
    image = None

    if kind == "math":
        a, b = random.randint(1, 20), random.randint(1, 20)
        op = random.choice(["+", "-", "*"])
        result = a + b if op == "+" else (a - b if op == "-" else a * b)
        answer = str(result)
        question = t(lang, "math", a=a, op=op, b=b)
        wrong = set()
        while len(wrong) < 3:
            n = result + random.choice([-3, -2, -1, 1, 2, 3])
            if str(n) != answer:
                wrong.add(str(n))
        options = list(wrong) + [answer]

    elif kind == "even_odd":
        n = random.randint(1, 99)
        answer = t(lang, "even") if n % 2 == 0 else t(lang, "odd")
        question = t(lang, "even_odd", n=n)
        options = [t(lang, "even"), t(lang, "odd")]

    elif kind == "emoji_count":
        emoji = random.choice(["🐱", "⭐", "🍎", "🔥", "💎", "🎯", "🌟"])
        count = random.randint(3, 8)
        answer = str(count)
        emojis = "  ".join([emoji] * count)
        question = t(lang, "emoji_count", emoji=emoji, emojis=emojis)
        wrong = set()
        while len(wrong) < 3:
            w = count + random.choice([-2, -1, 1, 2])
            if w > 0 and str(w) != answer:
                wrong.add(str(w))
        options = list(wrong) + [answer]

    elif kind == "sequence":
        start = random.randint(1, 10)
        step = random.randint(2, 6)
        seq = [start + i * step for i in range(4)]
        answer = str(start + 4 * step)
        seq_str = ", ".join(str(x) for x in seq)
        question = t(lang, "sequence", seq=seq_str)
        wrong = set()
        while len(wrong) < 3:
            w = int(answer) + random.choice([-step * 2, -step, step, step * 2])
            if str(w) != answer:
                wrong.add(str(w))
        options = list(wrong) + [answer]

    elif kind == "color":
        emoji = random.choice(list(COLOR_MAP.keys()))
        answer = t(lang, COLOR_MAP[emoji])
        question = t(lang, "color", emoji=emoji)
        wrong = [t(lang, ck) for ck in COLOR_MAP.values() if t(lang, ck) != answer]
        random.shuffle(wrong)
        options = wrong[:3] + [answer]

    elif kind == "image":
        num = random.randint(1000, 9999)
        answer = str(num)
        question = t(lang, "image_captcha")
        image = generate_captcha_image(answer)
        wrong = set()
        while len(wrong) < 3:
            delta = random.choice([-11, -7, -3, -1, 1, 3, 7, 11])
            w = num + delta
            if 1000 <= w <= 9999 and str(w) != answer:
                wrong.add(str(w))
        options = list(wrong) + [answer]

    random.shuffle(options)
    return question, options, answer, image, kind


def build_keyboard(user_id, options, prefix="cap"):
    buttons = [
        InlineKeyboardButton(str(o), callback_data=f"{prefix}:{user_id}:{o}")
        for o in options
    ]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    return InlineKeyboardMarkup(rows)


def captcha_text(lang, name, question, remaining, timeout):
    return (
        f"{t(lang, 'solve', name=name)}\n\n"
        f"*{question}*\n\n"
        f"{t(lang, 'timer', timeout=timeout, remaining=remaining)}"
    )


def toggle_captcha_type(current_str, toggle_type):
    if toggle_type not in ALL_CAPTCHA_TYPES:
        return current_str
    if current_str:
        current = set(current_str.split(","))
    else:
        current = set(ALL_CAPTCHA_TYPES)
    if toggle_type in current:
        if len(current) <= 1:
            return current_str
        current.discard(toggle_type)
    else:
        current.add(toggle_type)
    if current >= set(ALL_CAPTCHA_TYPES):
        return None
    return ",".join(ct for ct in ALL_CAPTCHA_TYPES if ct in current)


# ── Inline-настройки ─────────────────────────────────────────────────
def build_settings_text(chat_id, lang):
    s = get_settings(chat_id)
    wl = whitelist_count(chat_id)
    welcome_display = s["welcome_message"] or ("стандартное" if lang == "ru" else "default")
    types_display = s["captcha_types"] or ("все" if lang == "ru" else "all")
    log_display = s["log_channel"] or ("отключён" if lang == "ru" else "disabled")
    lang_display = s["lang"] or ("авто" if lang == "ru" else "auto")
    dm_display = ("вкл" if s["dm_captcha"] else "выкл") if lang == "ru" else ("on" if s["dm_captcha"] else "off")

    return (
        f"{t(lang, 'settings_title')}\n\n"
        f"{t(lang, 'settings_timeout', timeout=s['timeout'])}\n"
        f"{t(lang, 'settings_attempts', attempts=s['max_attempts'])}\n"
        f"{t(lang, 'settings_welcome', welcome=welcome_display)}\n"
        f"{t(lang, 'settings_whitelist', count=wl)}\n"
        f"{t(lang, 'settings_captcha_types', types=types_display)}\n"
        f"{t(lang, 'settings_log_channel', channel=log_display)}\n"
        f"{t(lang, 'settings_lang', lang=lang_display)}\n"
        f"{t(lang, 'settings_dm_captcha', status=dm_display)}"
    )


def build_settings_keyboard(chat_id, lang):
    s = get_settings(chat_id)
    active_types = set(s["captcha_types"].split(",")) if s["captcha_types"] else set(ALL_CAPTCHA_TYPES)
    current_lang = s.get("lang")
    dm_on = s.get("dm_captcha", 0)

    rows = []

    # Таймаут ±10
    rows.append([
        InlineKeyboardButton("⏱ -10", callback_data="st:to:-"),
        InlineKeyboardButton("⏱ +10", callback_data="st:to:+"),
    ])
    # Попытки ±1
    rows.append([
        InlineKeyboardButton("🔢 -1", callback_data="st:at:-"),
        InlineKeyboardButton("🔢 +1", callback_data="st:at:+"),
    ])
    # Типы капчи (по 3 в ряду)
    type_buttons = []
    for ct in ALL_CAPTCHA_TYPES:
        mark = "✅" if ct in active_types else "⬜"
        type_buttons.append(
            InlineKeyboardButton(f"{mark} {ct}", callback_data=f"st:ct:{ct}")
        )
    for i in range(0, len(type_buttons), 3):
        rows.append(type_buttons[i:i + 3])
    # Язык
    rows.append([
        InlineKeyboardButton(f"{'👉' if current_lang == 'ru' else '  '} RU", callback_data="st:lg:ru"),
        InlineKeyboardButton(f"{'👉' if current_lang == 'en' else '  '} EN", callback_data="st:lg:en"),
        InlineKeyboardButton(
            f"{'👉' if current_lang is None else '  '} {'Авто' if lang == 'ru' else 'Auto'}",
            callback_data="st:lg:auto",
        ),
    ])
    # ЛС-капча
    dm_label = f"💬 {'ЛС' if lang == 'ru' else 'DM'}: {'✅' if dm_on else '⬜'}"
    rows.append([InlineKeyboardButton(dm_label, callback_data="st:dm")])
    # Закрыть
    rows.append([
        InlineKeyboardButton(
            "❌ Закрыть" if lang == "ru" else "❌ Close",
            callback_data="st:close",
        )
    ])
    return InlineKeyboardMarkup(rows)


# ── Базовые действия ─────────────────────────────────────────────────
async def mute(chat_id, user_id, ctx):
    await ctx.bot.restrict_chat_member(
        chat_id, user_id,
        ChatPermissions(can_send_messages=False),
    )


async def unmute(chat_id, user_id, ctx):
    await ctx.bot.restrict_chat_member(
        chat_id, user_id,
        ChatPermissions(
            can_send_messages=True,
            can_send_other_messages=True,
            can_add_web_page_previews=True,
            can_send_polls=True,
            can_invite_users=True,
        ),
    )


async def kick(chat_id, user_id, ctx):
    try:
        await ctx.bot.ban_chat_member(chat_id, user_id)
        await ctx.bot.unban_chat_member(chat_id, user_id)
    except Exception:
        pass


async def send_captcha_message(target_chat, name_display, question,
                                max_attempts, timeout, keyboard, image, lang, ctx):
    """Отправить капчу — текст или фото."""
    text = captcha_text(lang, name_display, question, max_attempts, timeout)
    if image:
        return await ctx.bot.send_photo(
            chat_id=target_chat, photo=image, caption=text,
            reply_markup=keyboard, parse_mode="Markdown",
        )
    return await ctx.bot.send_message(
        chat_id=target_chat, text=text,
        reply_markup=keyboard, parse_mode="Markdown",
    )


# ── Таймаут ──────────────────────────────────────────────────────────
async def timeout_task(chat_id, user_id, msg_id, lang, ctx):
    settings = get_settings(chat_id)
    await asyncio.sleep(settings["timeout"])

    if chat_id not in pending or user_id not in pending[chat_id]:
        return

    data = pending[chat_id][user_id]
    full_name = data.get("full_name", str(user_id))
    is_dm = data.get("dm", False)
    dm_note_id = data.get("dm_note_id")
    del pending[chat_id][user_id]
    dm_reverse.pop(user_id, None)

    # Удаляем сообщение капчи
    try:
        await ctx.bot.delete_message(user_id if is_dm else chat_id, msg_id)
    except Exception:
        pass
    # Удаляем записку в группе
    if dm_note_id:
        try:
            await ctx.bot.delete_message(chat_id, dm_note_id)
        except Exception:
            pass

    await kick(chat_id, user_id, ctx)
    increment_stat(chat_id, "timed_out")
    logger.info("Таймаут: user_id=%d chat_id=%d → кикнут", user_id, chat_id)
    await ctx.bot.send_message(chat_id, t(lang, "kicked_timeout"))

    try:
        chat_obj = await ctx.bot.get_chat(chat_id)
        chat_title = chat_obj.title or str(chat_id)
    except Exception:
        chat_title = str(chat_id)
    await send_log(
        chat_id,
        t(lang, "log_timeout", name=full_name, user_id=user_id, chat=chat_title),
        ctx,
    )


# ── Обработчики ───────────────────────────────────────────────────────
async def on_join(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    member = update.chat_member
    if not member:
        return

    old = member.old_chat_member.status
    new = member.new_chat_member.status
    user = member.new_chat_member.user
    chat_id = member.chat.id

    if user.is_bot:
        return
    if new != "member" or old not in ("left", "kicked"):
        return
    if user.id in pending.get(chat_id, {}):
        return

    settings = get_settings(chat_id)
    lang = settings["lang"] if settings.get("lang") else get_lang(user)
    name_link = f"[{user.full_name}](tg://user?id={user.id})"
    chat_title = member.chat.title or str(chat_id)

    # Белый список
    if is_whitelisted(chat_id, user.id):
        await ctx.bot.send_message(
            chat_id, t(lang, "whitelist_skip", name=name_link), parse_mode="Markdown",
        )
        logger.info("Белый список: %s (id=%d) chat_id=%d", user.full_name, user.id, chat_id)
        await send_log(
            chat_id,
            t(lang, "log_whitelist_skip", name=user.full_name, user_id=user.id, chat=chat_title),
            ctx,
        )
        return

    try:
        await mute(chat_id, user.id, ctx)
    except Exception:
        return

    # Типы капчи
    types_str = settings.get("captcha_types")
    if types_str:
        allowed = [ct for ct in types_str.split(",") if ct in ALL_CAPTCHA_TYPES]
        if not allowed:
            allowed = list(ALL_CAPTCHA_TYPES)
    else:
        allowed = list(ALL_CAPTCHA_TYPES)

    question, options, answer, image, kind = make_captcha(lang, allowed)
    keyboard = build_keyboard(user.id, options)

    is_dm = False
    dm_note_id = None

    if settings.get("dm_captcha"):
        try:
            msg = await send_captcha_message(
                user.id, user.full_name, question,
                settings["max_attempts"], settings["timeout"],
                keyboard, image, lang, ctx,
            )
            is_dm = True
            dm_reverse[user.id] = chat_id
            note = await ctx.bot.send_message(
                chat_id, t(lang, "dm_sent", name=name_link), parse_mode="Markdown",
            )
            dm_note_id = note.message_id
        except Exception:
            # ЛС не удалось — капча в группе
            if image:
                image.seek(0)
            msg = await send_captcha_message(
                chat_id, name_link, question,
                settings["max_attempts"], settings["timeout"],
                keyboard, image, lang, ctx,
            )
    else:
        msg = await send_captcha_message(
            chat_id, name_link, question,
            settings["max_attempts"], settings["timeout"],
            keyboard, image, lang, ctx,
        )

    if chat_id not in pending:
        pending[chat_id] = {}

    display_name = user.full_name if is_dm else name_link
    task = asyncio.create_task(timeout_task(chat_id, user.id, msg.message_id, lang, ctx))
    pending[chat_id][user.id] = {
        "answer": answer,
        "message_id": msg.message_id,
        "task": task,
        "attempts": 0,
        "options": options,
        "question": question,
        "name_link": name_link,
        "display_name": display_name,
        "full_name": user.full_name,
        "lang": lang,
        "dm": is_dm,
        "dm_note_id": dm_note_id,
        "is_image": image is not None,
    }
    logger.info("Капча выдана: %s (id=%d) chat_id=%d lang=%s dm=%s kind=%s",
                user.full_name, user.id, chat_id, lang, is_dm, kind)


async def on_answer(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    parts = query.data.split(":")
    if len(parts) != 3:
        await query.answer()
        return

    _, uid_str, chosen = parts
    uid = int(uid_str)

    # Определяем chat_id: ЛС → обратный маппинг
    if query.message.chat.type == "private":
        chat_id = dm_reverse.get(uid)
        if chat_id is None:
            await query.answer()
            return
    else:
        chat_id = query.message.chat_id

    if query.from_user.id != uid:
        lang = get_lang(query.from_user)
        await query.answer(t(lang, "not_your"), show_alert=True)
        return

    if chat_id not in pending or uid not in pending[chat_id]:
        await query.answer()
        return

    data = pending[chat_id][uid]
    correct = data["answer"]
    lang = data["lang"]
    settings = get_settings(chat_id)

    # Название чата для логов
    if query.message.chat.type == "private":
        try:
            chat_obj = await ctx.bot.get_chat(chat_id)
            chat_title = chat_obj.title or str(chat_id)
        except Exception:
            chat_title = str(chat_id)
    else:
        chat_title = query.message.chat.title or str(chat_id)

    if chosen == correct:
        data["task"].cancel()
        del pending[chat_id][uid]
        dm_reverse.pop(uid, None)
        await query.answer(t(lang, "correct"))
        await query.message.delete()

        # Удаляем записку в группе
        if data.get("dm_note_id"):
            try:
                await ctx.bot.delete_message(chat_id, data["dm_note_id"])
            except Exception:
                pass

        await unmute(chat_id, uid, ctx)
        increment_stat(chat_id, "passed")
        add_to_whitelist(chat_id, uid)

        welcome = settings.get("welcome_message")
        if welcome:
            text = welcome.replace("{name}", data["name_link"])
        else:
            text = t(lang, "welcome_default", name=data["name_link"])

        logger.info("Капча пройдена: user_id=%d chat_id=%d", uid, chat_id)
        await ctx.bot.send_message(chat_id, text, parse_mode="Markdown")
        await send_log(
            chat_id,
            t(lang, "log_passed", name=data["full_name"], user_id=uid, chat=chat_title),
            ctx,
        )
    else:
        data["attempts"] += 1
        remaining = settings["max_attempts"] - data["attempts"]

        if remaining <= 0:
            data["task"].cancel()
            del pending[chat_id][uid]
            dm_reverse.pop(uid, None)
            await query.answer(t(lang, "wrong_last"), show_alert=True)
            await query.message.delete()

            if data.get("dm_note_id"):
                try:
                    await ctx.bot.delete_message(chat_id, data["dm_note_id"])
                except Exception:
                    pass

            await kick(chat_id, uid, ctx)
            increment_stat(chat_id, "failed")
            logger.info("Капча провалена: user_id=%d chat_id=%d → кикнут", uid, chat_id)
            await ctx.bot.send_message(
                chat_id,
                t(lang, "kicked_fail", name=data["name_link"]),
                parse_mode="Markdown",
            )
            await send_log(
                chat_id,
                t(lang, "log_failed", name=data["full_name"], user_id=uid, chat=chat_title),
                ctx,
            )
        else:
            await query.answer(t(lang, "wrong", remaining=remaining), show_alert=True)
            random.shuffle(data["options"])
            try:
                cap_text = captcha_text(
                    lang, data["display_name"], data["question"],
                    remaining, settings["timeout"],
                )
                kb = build_keyboard(uid, data["options"])
                if data.get("is_image"):
                    await query.message.edit_caption(
                        caption=cap_text, reply_markup=kb, parse_mode="Markdown",
                    )
                else:
                    await query.message.edit_text(
                        text=cap_text, reply_markup=kb, parse_mode="Markdown",
                    )
            except Exception:
                pass


async def on_service_message(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        await update.message.delete()
    except Exception:
        pass


# ── Команды ──────────────────────────────────────────────────────────
async def on_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    lang = get_lang(update.effective_user)
    username = ctx.bot.username
    btn_text = "➕ Добавить в группу" if lang == "ru" else "➕ Add to group"
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton(btn_text, url=f"https://t.me/{username}?startgroup=true")
    ]])
    await update.message.reply_text(t(lang, "dm_start"), reply_markup=keyboard)


async def on_settings(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    lang = get_chat_lang(chat_id, update.effective_user)

    if not await is_admin(chat_id, user_id, ctx.bot):
        await update.message.reply_text(t(lang, "not_admin"))
        return

    await update.message.reply_text(
        build_settings_text(chat_id, lang),
        reply_markup=build_settings_keyboard(chat_id, lang),
    )


async def on_settings_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    chat_id = query.message.chat_id
    user_id = query.from_user.id
    lang = get_chat_lang(chat_id, query.from_user)

    if not await is_admin(chat_id, user_id, ctx.bot):
        await query.answer(t(lang, "not_admin"), show_alert=True)
        return

    parts = query.data.split(":")
    action = parts[1] if len(parts) > 1 else ""
    value = parts[2] if len(parts) > 2 else ""

    settings = get_settings(chat_id)

    if action == "to":
        cur = settings["timeout"]
        new_val = min(300, cur + 10) if value == "+" else max(10, cur - 10)
        set_setting(chat_id, timeout=new_val)

    elif action == "at":
        cur = settings["max_attempts"]
        new_val = min(10, cur + 1) if value == "+" else max(1, cur - 1)
        set_setting(chat_id, max_attempts=new_val)

    elif action == "ct":
        new_str = toggle_captcha_type(settings.get("captcha_types"), value)
        set_setting(chat_id, captcha_types=new_str)

    elif action == "lg":
        if value == "auto":
            set_setting(chat_id, lang=None)
        elif value in ("ru", "en"):
            set_setting(chat_id, lang=value)

    elif action == "dm":
        set_setting(chat_id, dm_captcha=0 if settings.get("dm_captcha") else 1)

    elif action == "close":
        await query.answer()
        try:
            await query.message.delete()
        except Exception:
            pass
        return

    new_lang = get_chat_lang(chat_id, query.from_user)
    try:
        await query.message.edit_text(
            text=build_settings_text(chat_id, new_lang),
            reply_markup=build_settings_keyboard(chat_id, new_lang),
        )
    except Exception:
        pass
    await query.answer()


async def on_timeout(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    lang = get_chat_lang(chat_id, update.effective_user)

    if not await is_admin(chat_id, user_id, ctx.bot):
        await update.message.reply_text(t(lang, "not_admin"))
        return
    if not ctx.args or not ctx.args[0].isdigit():
        await update.message.reply_text(t(lang, "usage_timeout"))
        return

    val = max(10, min(300, int(ctx.args[0])))
    set_setting(chat_id, timeout=val)
    await update.message.reply_text(t(lang, "timeout_set", timeout=val))


async def on_attempts(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    lang = get_chat_lang(chat_id, update.effective_user)

    if not await is_admin(chat_id, user_id, ctx.bot):
        await update.message.reply_text(t(lang, "not_admin"))
        return
    if not ctx.args or not ctx.args[0].isdigit():
        await update.message.reply_text(t(lang, "usage_attempts"))
        return

    val = max(1, min(10, int(ctx.args[0])))
    set_setting(chat_id, max_attempts=val)
    await update.message.reply_text(t(lang, "attempts_set", attempts=val))


async def on_welcome(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    lang = get_chat_lang(chat_id, update.effective_user)

    if not await is_admin(chat_id, user_id, ctx.bot):
        await update.message.reply_text(t(lang, "not_admin"))
        return
    if not ctx.args:
        await update.message.reply_text(t(lang, "usage_welcome"))
        return

    text = " ".join(ctx.args)
    if text.lower() == "reset":
        set_setting(chat_id, welcome_message=None)
        await update.message.reply_text(t(lang, "welcome_reset"))
    else:
        set_setting(chat_id, welcome_message=text)
        await update.message.reply_text(t(lang, "welcome_set"))


async def on_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    lang = get_chat_lang(chat_id, update.effective_user)

    if not await is_admin(chat_id, user_id, ctx.bot):
        await update.message.reply_text(t(lang, "not_admin"))
        return

    s = get_stats(chat_id)
    wl = whitelist_count(chat_id)
    total = s["passed"] + s["failed"] + s["timed_out"]
    rate = round(s["passed"] / total * 100, 1) if total > 0 else 0

    text = (
        f"{t(lang, 'stats_title')}\n\n"
        f"{t(lang, 'stats_passed', passed=s['passed'])}\n"
        f"{t(lang, 'stats_failed', failed=s['failed'])}\n"
        f"{t(lang, 'stats_timeout', timed_out=s['timed_out'])}\n"
        f"{t(lang, 'stats_whitelisted', whitelisted=wl)}\n"
        f"{t(lang, 'stats_rate', rate=rate)}"
    )
    await update.message.reply_text(text)


async def on_resetstats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    lang = get_chat_lang(chat_id, update.effective_user)

    if not await is_admin(chat_id, user_id, ctx.bot):
        await update.message.reply_text(t(lang, "not_admin"))
        return
    reset_stats(chat_id)
    await update.message.reply_text(t(lang, "stats_reset_done"))


async def on_whitelist(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    lang = get_chat_lang(chat_id, update.effective_user)

    if not await is_admin(chat_id, user_id, ctx.bot):
        await update.message.reply_text(t(lang, "not_admin"))
        return
    if not ctx.args:
        await update.message.reply_text(t(lang, "usage_whitelist"))
        return

    action = ctx.args[0].lower()

    if action == "list":
        users = get_whitelist_users(chat_id)
        if not users:
            await update.message.reply_text(t(lang, "whitelist_empty"))
            return
        lines = []
        for wl_uid in users:
            try:
                m = await ctx.bot.get_chat_member(chat_id, wl_uid)
                lines.append(f"• {m.user.full_name} (ID: {wl_uid})")
            except Exception:
                lines.append(f"• ID: {wl_uid}")
        await update.message.reply_text(
            t(lang, "whitelist_list", count=len(users), users="\n".join(lines))
        )
        return

    if action in ("add", "remove"):
        target_id = None
        target_name = None

        if update.message.reply_to_message and update.message.reply_to_message.from_user:
            target_id = update.message.reply_to_message.from_user.id
            target_name = update.message.reply_to_message.from_user.full_name
        elif len(ctx.args) > 1 and ctx.args[1].lstrip("-").isdigit():
            target_id = int(ctx.args[1])
            try:
                m = await ctx.bot.get_chat_member(chat_id, target_id)
                target_name = m.user.full_name
            except Exception:
                target_name = str(target_id)

        if target_id is None:
            await update.message.reply_text(t(lang, "usage_whitelist"))
            return

        if action == "add":
            add_to_whitelist(chat_id, target_id)
            await update.message.reply_text(t(lang, "whitelist_added", user=target_name))
        else:
            if remove_from_whitelist(chat_id, target_id):
                await update.message.reply_text(t(lang, "whitelist_removed", user=target_name))
            else:
                await update.message.reply_text(t(lang, "whitelist_not_found"))
        return

    await update.message.reply_text(t(lang, "usage_whitelist"))


async def on_captcha_types(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    lang = get_chat_lang(chat_id, update.effective_user)
    available = ", ".join(ALL_CAPTCHA_TYPES)

    if not await is_admin(chat_id, user_id, ctx.bot):
        await update.message.reply_text(t(lang, "not_admin"))
        return

    if not ctx.args:
        settings = get_settings(chat_id)
        current = settings.get("captcha_types") or available
        await update.message.reply_text(
            t(lang, "captcha_types_current", types=current, available=available)
        )
        return

    text = ctx.args[0].lower()
    if text == "reset":
        set_setting(chat_id, captcha_types=None)
        await update.message.reply_text(t(lang, "captcha_types_set", types=available))
        return

    requested = [ct.strip() for ct in text.split(",") if ct.strip()]
    valid = [ct for ct in requested if ct in ALL_CAPTCHA_TYPES]
    invalid = [ct for ct in requested if ct not in ALL_CAPTCHA_TYPES]

    if invalid:
        await update.message.reply_text(
            t(lang, "captcha_types_invalid", invalid=", ".join(invalid), available=available)
        )
        return
    if not valid:
        await update.message.reply_text(t(lang, "usage_captcha_types", available=available))
        return

    set_setting(chat_id, captcha_types=",".join(valid))
    await update.message.reply_text(t(lang, "captcha_types_set", types=", ".join(valid)))


async def on_setlog(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    lang = get_chat_lang(chat_id, update.effective_user)

    if not await is_admin(chat_id, user_id, ctx.bot):
        await update.message.reply_text(t(lang, "not_admin"))
        return
    if not ctx.args:
        await update.message.reply_text(t(lang, "usage_setlog"))
        return

    text = ctx.args[0]
    if text.lower() == "reset":
        set_setting(chat_id, log_channel=None)
        await update.message.reply_text(t(lang, "log_reset"))
        return
    set_setting(chat_id, log_channel=text)
    await update.message.reply_text(t(lang, "log_set", channel=text))


async def on_lang(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    lang = get_chat_lang(chat_id, update.effective_user)

    if not await is_admin(chat_id, user_id, ctx.bot):
        await update.message.reply_text(t(lang, "not_admin"))
        return
    if not ctx.args:
        await update.message.reply_text(t(lang, "usage_lang"))
        return

    choice = ctx.args[0].lower()
    if choice == "reset":
        set_setting(chat_id, lang=None)
        await update.message.reply_text(t(lang, "lang_reset"))
        return
    if choice not in ("ru", "en"):
        await update.message.reply_text(t(lang, "usage_lang"))
        return
    set_setting(chat_id, lang=choice)
    await update.message.reply_text(t(choice, "lang_set", lang=choice))


# ── /ban /unban ──────────────────────────────────────────────────────
async def on_ban(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    lang = get_chat_lang(chat_id, update.effective_user)

    if not await is_admin(chat_id, user_id, ctx.bot):
        await update.message.reply_text(t(lang, "not_admin"))
        return

    target_id = None
    target_name = None

    if update.message.reply_to_message and update.message.reply_to_message.from_user:
        target_id = update.message.reply_to_message.from_user.id
        target_name = update.message.reply_to_message.from_user.full_name
    elif ctx.args and ctx.args[0].lstrip("-").isdigit():
        target_id = int(ctx.args[0])
        try:
            m = await ctx.bot.get_chat_member(chat_id, target_id)
            target_name = m.user.full_name
        except Exception:
            target_name = str(target_id)

    if target_id is None:
        await update.message.reply_text(t(lang, "usage_ban"))
        return

    try:
        await ctx.bot.ban_chat_member(chat_id, target_id)
        await update.message.reply_text(t(lang, "banned", name=target_name))
    except Exception:
        await update.message.reply_text(t(lang, "ban_failed"))


async def on_unban(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    lang = get_chat_lang(chat_id, update.effective_user)

    if not await is_admin(chat_id, user_id, ctx.bot):
        await update.message.reply_text(t(lang, "not_admin"))
        return

    target_id = None
    target_name = None

    if update.message.reply_to_message and update.message.reply_to_message.from_user:
        target_id = update.message.reply_to_message.from_user.id
        target_name = update.message.reply_to_message.from_user.full_name
    elif ctx.args and ctx.args[0].lstrip("-").isdigit():
        target_id = int(ctx.args[0])
        target_name = str(target_id)

    if target_id is None:
        await update.message.reply_text(t(lang, "usage_unban"))
        return

    try:
        await ctx.bot.unban_chat_member(chat_id, target_id)
        await update.message.reply_text(t(lang, "unbanned", name=target_name))
    except Exception:
        await update.message.reply_text(t(lang, "unban_failed"))


# ── /testcaptcha ─────────────────────────────────────────────────────
async def on_testcaptcha(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id
    lang = get_chat_lang(chat_id, update.effective_user)

    if update.effective_chat.type == "private":
        await update.message.reply_text(t(lang, "test_not_group"))
        return

    if not await is_admin(chat_id, user_id, ctx.bot):
        await update.message.reply_text(t(lang, "not_admin"))
        return

    settings = get_settings(chat_id)
    types_str = settings.get("captcha_types")
    if types_str:
        allowed = [ct for ct in types_str.split(",") if ct in ALL_CAPTCHA_TYPES]
        if not allowed:
            allowed = list(ALL_CAPTCHA_TYPES)
    else:
        allowed = list(ALL_CAPTCHA_TYPES)

    question, options, answer, image, kind = make_captcha(lang, allowed)
    keyboard = build_keyboard(user_id, options, prefix="tc")

    text = f"{t(lang, 'test_captcha_title', kind=kind)}\n\n*{question}*"

    if image:
        msg = await update.message.reply_photo(
            photo=image, caption=text, reply_markup=keyboard, parse_mode="Markdown",
        )
    else:
        msg = await update.message.reply_text(
            text, reply_markup=keyboard, parse_mode="Markdown",
        )

    test_captcha[(chat_id, msg.message_id)] = {"answer": answer, "user_id": user_id}


async def on_test_answer(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    parts = query.data.split(":")
    if len(parts) != 3:
        await query.answer()
        return

    _, uid_str, chosen = parts
    uid = int(uid_str)

    if query.from_user.id != uid:
        lang = get_lang(query.from_user)
        await query.answer(t(lang, "not_your"), show_alert=True)
        return

    key = (query.message.chat_id, query.message.message_id)
    data = test_captcha.get(key)
    if not data:
        await query.answer()
        return

    lang = get_chat_lang(query.message.chat_id, query.from_user)

    if chosen == data["answer"]:
        await query.answer(t(lang, "correct"), show_alert=True)
    else:
        await query.answer(
            f"{t(lang, 'wrong_last')} {t(lang, 'test_answer', answer=data['answer'])}",
            show_alert=True,
        )

    test_captcha.pop(key, None)
    try:
        await query.message.delete()
    except Exception:
        pass


# ── Graceful shutdown ────────────────────────────────────────────────
async def on_shutdown(app: Application) -> None:
    """Размьютить всех ожидающих при остановке бота."""
    count = 0
    for chat_id, users in list(pending.items()):
        for user_id, data in list(users.items()):
            data["task"].cancel()
            try:
                await app.bot.restrict_chat_member(
                    chat_id, user_id,
                    ChatPermissions(
                        can_send_messages=True,
                        can_send_other_messages=True,
                        can_add_web_page_previews=True,
                        can_send_polls=True,
                        can_invite_users=True,
                    ),
                )
                count += 1
            except Exception:
                pass
            # Удаляем сообщение капчи
            try:
                msg_chat = user_id if data.get("dm") else chat_id
                await app.bot.delete_message(msg_chat, data["message_id"])
            except Exception:
                pass
            # Удаляем записку в группе
            if data.get("dm_note_id"):
                try:
                    await app.bot.delete_message(chat_id, data["dm_note_id"])
                except Exception:
                    pass
    pending.clear()
    dm_reverse.clear()
    test_captcha.clear()
    logger.info("Shutdown: размьючено %d пользователей", count)


# ── Запуск ────────────────────────────────────────────────────────────
def main():
    init_db()
    asyncio.set_event_loop(asyncio.new_event_loop())
    app = Application.builder().token(BOT_TOKEN).post_stop(on_shutdown).build()

    # Команды
    app.add_handler(CommandHandler("start", on_start))
    app.add_handler(CommandHandler("settings", on_settings))
    app.add_handler(CommandHandler("timeout", on_timeout))
    app.add_handler(CommandHandler("attempts", on_attempts))
    app.add_handler(CommandHandler("welcome", on_welcome))
    app.add_handler(CommandHandler("stats", on_stats))
    app.add_handler(CommandHandler("resetstats", on_resetstats))
    app.add_handler(CommandHandler("whitelist", on_whitelist))
    app.add_handler(CommandHandler("captcha_types", on_captcha_types))
    app.add_handler(CommandHandler("setlog", on_setlog))
    app.add_handler(CommandHandler("lang", on_lang))
    app.add_handler(CommandHandler("ban", on_ban))
    app.add_handler(CommandHandler("unban", on_unban))
    app.add_handler(CommandHandler("testcaptcha", on_testcaptcha))

    # Callback-кнопки
    app.add_handler(CallbackQueryHandler(on_answer, pattern=r"^cap:"))
    app.add_handler(CallbackQueryHandler(on_test_answer, pattern=r"^tc:"))
    app.add_handler(CallbackQueryHandler(on_settings_button, pattern=r"^st:"))

    # Вступление и сервисные сообщения
    app.add_handler(ChatMemberHandler(on_join, ChatMemberHandler.CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, on_service_message))

    logger.info("Бот запущен")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
