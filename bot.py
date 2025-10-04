# nxrxbot_complete_final.py
# بوت أرقام مجانية - Complete Bot with All Features
# Enhanced Version with New Token and Name

import os
import sqlite3
import telebot
from telebot import types
import random
import time
import threading
from datetime import datetime
import re
import logging

# ---------------------------
# CONFIGURATION - UPDATED
# ---------------------------

BOT_TOKEN = os.environ.get("BOT_TOKEN", "8471489353:AAF1KUZgkyjk98n04aSQH3y69yQQ5ILTJRg")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "7237912884"))
DB_PATH = os.environ.get("DB_PATH", "free_numbers_bot.db")
PROOF_CHANNEL_DEFAULT = os.environ.get("PROOF_CHANNEL", "@RC_OPT")
ACTIVATION_CHANNEL_DEFAULT = os.environ.get("ACTIVATION_CHANNEL", "@TRICKSMASTAR")

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ---------------------------
# GLOBAL STATE VARIABLES
# ---------------------------

BROWSE = {}  # User browsing state: {user_id: {country_id, last_number_id, last_msg}}
ADMIN_STATE = {}  # Admin workflow state
AWAITING_PROOF = {}  # Users waiting to submit proof

# ---------------------------
# DATABASE SETUP - ENHANCED
# ---------------------------

def init_db():
    """Initialize database with all required tables and columns - ENHANCED"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        
        # Enable foreign keys
        cur.execute("PRAGMA foreign_keys = ON")
        
        # Create users table with banned column
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                joined_at TEXT DEFAULT CURRENT_TIMESTAMP,
                notified_admin INTEGER DEFAULT 0,
                banned INTEGER DEFAULT 0
            )
        """)
        
        # Create countries table with activation_channel column
        cur.execute("""
            CREATE TABLE IF NOT EXISTS countries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE,
                flag TEXT,
                platform TEXT DEFAULT 'Telegram',
                activation_channel TEXT
            )
        """)
        
        # Create numbers table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS numbers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                country_id INTEGER,
                number TEXT,
                platform TEXT,
                added_by INTEGER,
                added_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(country_id) REFERENCES countries(id) ON DELETE CASCADE
            )
        """)
        
        # Create settings table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        
        # Create mandatory_channels table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS mandatory_channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel TEXT UNIQUE
            )
        """)
        
        # Create proofs table with country_name column
        cur.execute("""
            CREATE TABLE IF NOT EXISTS proofs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                number TEXT,
                platform TEXT,
                code TEXT,
                country_name TEXT,
                posted_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create advertisements table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS advertisements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                content TEXT,
                created_by INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                sent_to INTEGER DEFAULT 0
            )
        """)
        
        # Create logs table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                who INTEGER,
                action TEXT,
                meta TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Insert default settings if they don't exist
        cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", 
                   ("activation_channel", ACTIVATION_CHANNEL_DEFAULT))
        cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", 
                   ("proof_channel", PROOF_CHANNEL_DEFAULT))
        
        # Check if new columns exist, if not add them
        try:
            cur.execute("SELECT banned FROM users LIMIT 1")
        except sqlite3.OperationalError:
            logger.info("Adding banned column to users table")
            cur.execute("ALTER TABLE users ADD COLUMN banned INTEGER DEFAULT 0")
        
        try:
            cur.execute("SELECT activation_channel FROM countries LIMIT 1")
        except sqlite3.OperationalError:
            logger.info("Adding activation_channel column to countries table")
            cur.execute("ALTER TABLE countries ADD COLUMN activation_channel TEXT")
        
        try:
            cur.execute("SELECT country_name FROM proofs LIMIT 1")
        except sqlite3.OperationalError:
            logger.info("Adding country_name column to proofs table")
            cur.execute("ALTER TABLE proofs ADD COLUMN country_name TEXT")
        
        conn.commit()
        logger.info("Database initialized successfully")
        
    except Exception as e:
        logger.error(f"Database initialization error: {e}")
        raise
    finally:
        conn.close()

# Initialize database
init_db()

# ---------------------------
# DATABASE HELPERS - FIXED
# ---------------------------

def db_connect():
    """Create database connection with row factory"""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def add_user_if_not_exists(user):
    """Add user to database if not exists"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM users WHERE id = ?", (user.id,))
        if not cur.fetchone():
            cur.execute(
                "INSERT INTO users (id, username, first_name, last_name, notified_admin) VALUES (?,?,?,?,0)",
                (user.id, user.username or "", user.first_name or "", user.last_name or "")
            )
            conn.commit()
            logger.info(f"New user added: {user.id} - @{user.username}")
    except Exception as e:
        logger.error(f"Error adding user: {e}")
    finally:
        conn.close()

def mark_user_notified(user_id):
    """Mark user as notified to admin"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE users SET notified_admin = 1 WHERE id = ?", (user_id,))
        conn.commit()
    except Exception as e:
        logger.error(f"Error marking user notified: {e}")
    finally:
        conn.close()

def user_was_notified(user_id):
    """Check if user was notified to admin"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT notified_admin FROM users WHERE id = ?", (user_id,))
        r = cur.fetchone()
        return bool(r and r["notified_admin"])
    except Exception as e:
        logger.error(f"Error checking user notification: {e}")
        return False
    finally:
        conn.close()

def insert_log(who, action, meta=""):
    """Insert log entry"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO logs (who, action, meta) VALUES (?,?,?)", (who, action, meta))
        conn.commit()
    except Exception as e:
        logger.error(f"Error inserting log: {e}")
    finally:
        conn.close()

# ---------------------------
# USER MANAGEMENT FUNCTIONS - ENHANCED
# ---------------------------

def ban_user(user_id):
    """Ban user by ID"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE users SET banned = 1 WHERE id = ?", (user_id,))
        conn.commit()
        insert_log(ADMIN_ID, "ban_user", f"user_id={user_id}")
        logger.info(f"User banned: {user_id}")
        return True
    except Exception as e:
        logger.error(f"Error banning user {user_id}: {e}")
        return False
    finally:
        conn.close()

def unban_user(user_id):
    """Unban user by ID"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE users SET banned = 0 WHERE id = ?", (user_id,))
        conn.commit()
        insert_log(ADMIN_ID, "unban_user", f"user_id={user_id}")
        logger.info(f"User unbanned: {user_id}")
        return True
    except Exception as e:
        logger.error(f"Error unbanning user {user_id}: {e}")
        return False
    finally:
        conn.close()

def is_user_banned(user_id):
    """Check if user is banned"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT banned FROM users WHERE id = ?", (user_id,))
        r = cur.fetchone()
        return bool(r and r["banned"])
    except Exception as e:
        logger.error(f"Error checking user ban status: {e}")
        return False
    finally:
        conn.close()

# ---------------------------
# SETTINGS HELPERS - FIXED
# ---------------------------

def set_setting(key, value):
    """Set setting value"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", (key, value))
        conn.commit()
        insert_log(ADMIN_ID, f"set_setting {key}", value)
        logger.info(f"Setting updated: {key} = {value}")
    except Exception as e:
        logger.error(f"Error setting setting: {e}")
    finally:
        conn.close()

def get_setting(key, default=None):
    """Get setting value"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT value FROM settings WHERE key = ?", (key,))
        r = cur.fetchone()
        return r["value"] if r else default
    except Exception as e:
        logger.error(f"Error getting setting: {e}")
        return default
    finally:
        conn.close()

def add_mandatory_channel(channel):
    """Add mandatory channel"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("INSERT OR IGNORE INTO mandatory_channels (channel) VALUES (?)", (channel,))
        conn.commit()
        insert_log(ADMIN_ID, "add_mandatory_channel", channel)
        logger.info(f"Mandatory channel added: {channel}")
    except Exception as e:
        logger.error(f"Error adding mandatory channel: {e}")
    finally:
        conn.close()

def remove_mandatory_channel(channel):
    """Remove mandatory channel"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM mandatory_channels WHERE channel = ?", (channel,))
        conn.commit()
        insert_log(ADMIN_ID, "remove_mandatory_channel", channel)
        logger.info(f"Mandatory channel removed: {channel}")
    except Exception as e:
        logger.error(f"Error removing mandatory channel: {e}")
    finally:
        conn.close()

def list_mandatory_channels():
    """List all mandatory channels"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT channel FROM mandatory_channels")
        rows = cur.fetchall()
        return [r["channel"] for r in rows]
    except Exception as e:
        logger.error(f"Error listing mandatory channels: {e}")
        return []
    finally:
        conn.close()

# ---------------------------
# COUNTRY MANAGEMENT - ENHANCED WITH ACTIVATION CHANNEL
# ---------------------------

def update_country_activation_channel(country_id, channel):
    """Update activation channel for specific country"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE countries SET activation_channel = ? WHERE id = ?", (channel, country_id))
        conn.commit()
        insert_log(ADMIN_ID, "update_country_channel", f"country_id={country_id} channel={channel}")
        logger.info(f"Country {country_id} activation channel updated to {channel}")
        return True
    except Exception as e:
        logger.error(f"Error updating country activation channel: {e}")
        return False
    finally:
        conn.close()

def get_country_activation_channel(country_id):
    """Get activation channel for specific country"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT activation_channel FROM countries WHERE id = ?", (country_id,))
        r = cur.fetchone()
        return r["activation_channel"] if r and r["activation_channel"] else None
    except Exception as e:
        logger.error(f"Error getting country activation channel: {e}")
        return None
    finally:
        conn.close()

# ---------------------------
# ADVERTISEMENTS MANAGEMENT - NEW
# ---------------------------

def create_advertisement(title, content, created_by):
    """Create new advertisement"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO advertisements (title, content, created_by) VALUES (?, ?, ?)", 
                   (title, content, created_by))
        conn.commit()
        ad_id = cur.lastrowid
        insert_log(created_by, "create_ad", f"title={title}")
        logger.info(f"Advertisement created: {title} (ID: {ad_id})")
        return ad_id
    except Exception as e:
        logger.error(f"Error creating advertisement: {e}")
        return None
    finally:
        conn.close()

def get_advertisements(limit=10):
    """Get recent advertisements"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM advertisements ORDER BY created_at DESC LIMIT ?", (limit,))
        return cur.fetchall()
    except Exception as e:
        logger.error(f"Error getting advertisements: {e}")
        return []
    finally:
        conn.close()

def update_advertisement_sent_count(ad_id, sent_count):
    """Update advertisement sent count"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE advertisements SET sent_to = ? WHERE id = ?", (sent_count, ad_id))
        conn.commit()
    except Exception as e:
        logger.error(f"Error updating advertisement sent count: {e}")
    finally:
        conn.close()

# ---------------------------
# UTILITY FUNCTIONS - FIXED
# ---------------------------

def is_admin(user_id):
    """Check if user is admin"""
    return user_id == ADMIN_ID

def decorate_number(n):
    """Format number with proper decoration"""
    if not n.startswith("+"):
        n = "+" + n
    return f"<code>{n}</code>"

def safe_send(user_id, text, reply_markup=None, **kwargs):
    """Safely send message with error handling"""
    try:
        return bot.send_message(user_id, text, reply_markup=reply_markup, **kwargs)
    except Exception as e:
        logger.error(f"Failed to send message to {user_id}: {e}")
        insert_log(ADMIN_ID, "send_failed", f"user={user_id} error={e}")
        return None

def safe_edit_message(text, chat_id, message_id, reply_markup=None):
    """Safely edit message with error handling"""
    try:
        bot.edit_message_text(text, chat_id=chat_id, message_id=message_id, reply_markup=reply_markup)
        return True
    except Exception as e:
        logger.error(f"Failed to edit message {message_id} in chat {chat_id}: {e}")
        return False

def safe_delete_message(chat_id, message_id):
    """Safely delete message with error handling"""
    try:
        bot.delete_message(chat_id, message_id)
        return True
    except Exception as e:
        logger.error(f"Failed to delete message {message_id} from chat {chat_id}: {e}")
        return False

def get_bot_username():
    """Get bot username safely"""
    try:
        return bot.get_me().username
    except Exception as e:
        logger.error(f"Error getting bot username: {e}")
        return "NRSMSBOT"

# ---------------------------
# PROOF VALIDATION AND FORMATTING - ENHANCED
# ---------------------------

def validate_proof_code(code):
    """Validate proof code - must be 6 digits or more, numbers only"""
    if not code:
        return False
    
    # Remove any spaces or special characters
    clean_code = re.sub(r'[^\d]', '', code)
    
    # Check if it's at least 6 digits and contains only numbers
    if len(clean_code) >= 6 and clean_code.isdigit():
        return clean_code
    return False

def format_proof_message(user, number, platform, code, country_name, country_flag):
    """Format proof message with enhanced decoration"""
    # Mask number for privacy
    full_number = number or ""
    if len(full_number) >= 6:
        masked_number = f"{full_number[:3]}...{full_number[-2:]}"
    else:
        masked_number = "***"
    
    return f"""✅ <b>إثبات تفعيل جديد</b>

🏴 <b>الدولة:</b> {country_flag} {country_name}
👤 <b>المستخدم:</b> @{user.username or 'بدون'} 
🆔 <b>الايدي:</b> <code>{user.id}</code>
📞 <b>الرقم:</b> <code>{masked_number}</code>
🖥️ <b>المنصة:</b> {platform}
🔢 <b>الكود:</b> <code>{code}</code>
⏰ <b>الوقت:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

👨‍💻 <b>المطور:</b> @GR_3D
    """

# ---------------------------
# USER EXPERIENCE TEXTS - UPDATED WITH NEW BOT NAME
# ---------------------------

WELCOME_TEXT = """🎉 <b>مرحباً بك في بوت أرقام مجانية!</b> 🎉

🤖 <i>البوت المتكامل للحصول على أرقام التفعيل المجانية</i>

📲 <b>المميزات:</b>
• 🗺️ تصفح الأرقام حسب الدولة
• 🔄 تغيير الأرقام بسهولة
• 📩 طلب رموز التفعيل
• ✅ مشاركة إثباتات النجاح

🚀 <b>ابدأ الآن بالضغط على:</b> <code>احصل على رقم</code>

👨‍💻 <b>المطور:</b> @GR_3D

⚡ استمتع بتجربة سلسة وممتعة!
"""

HELP_TEXT = """📚 <b>دليل استخدام بوت أرقام مجانية</b>

🔹 <b>كيفية العمل:</b>
1️⃣ اضغط على «احصل على رقم» لاختيار الدولة 🌍
2️⃣ اختر الدولة المطلوبة من القائمة 🏴
3️⃣ اضغط على «تغيير الرقم» للحصول على رقم جديد 🔄
4️⃣ استخدم «طلب الكود» للانتقال لقناة التفعيل 📩
5️⃣ بعد استلام الكود، اضغط على «إثبات سحب» لإرسال الإثبات ✅

🔹 <b>ملاحظات مهمة:</b>
• ⏱️ الأرقام متجددة تلقائياً
• 🔒 خصوصيتك محفوظة
• 📞 دعم فني متاح عبر المشرف

👨‍💻 <b>المطور:</b> @GR_3D

🎯 <b>للحصول على مساعدة إضافية:</b>
تواصل مع المشرف مباشرة.
"""

ADMIN_HELP_TEXT = """🎛️ <b>دليل استخدام لوحة التحكم</b>

🔹 <b>الميزات المتاحة:</b>
• 🌍 إدارة الدول والأرقام
• 📞 إضافة وحذف الأرقام
• 🔗 تعيين القنوات
• 📢 الإذاعة للمستخدمين
• 🪧 نظام الإعلانات
• 👤 حظر المستخدمين
• 📊 عرض الإحصائيات

🔹 <b>نصائح سريعة:</b>
• استخدم الأزرار للتنقل بين الميزات
• اتبع التعليمات خطوة بخطوة
• احتفظ بنسخة احتياطية من البيانات المهمة

👨‍💻 <b>المطور:</b> @GR_3D
"""

# ---------------------------
# ADMIN PANEL - ENHANCED WITH NEW FEATURES
# ---------------------------

def admin_main_keyboard():
    """Create admin main keyboard - ENHANCED"""
    markup = types.InlineKeyboardMarkup(row_width=2)
    
    buttons = [
        ["➕ إضافة دولة", "adm_add_country"],
        ["📦 إضافة أرقام", "adm_add_numbers"],
        ["🗑️ حذف أرقام", "adm_delete_numbers"],
        ["🌐 إدارة الدول", "adm_manage_countries"],
        ["🔗 قناة التفعيلات", "adm_set_activation"],
        ["📢 قناة الإثباتات", "adm_set_proof"],
        ["🔒 قنوات إجبارية", "adm_manage_channels"],
        ["📢 إذاعة", "adm_broadcast"],
        ["🪧 إعلانات", "adm_advertisements"],
        ["👤 حظر مستخدم", "adm_ban_user"],
        ["📋 الإثباتات", "adm_list_proofs"],
        ["📊 الإحصائيات", "adm_stats"],
        ["🆘 مساعدة المشرف", "adm_help"],
        ["🔙 رجوع للرئيسية", "back_main"]
    ]
    
    # Arrange buttons in rows of 2
    for i in range(0, len(buttons) - 1, 2):
        markup.row(
            types.InlineKeyboardButton(buttons[i][0], callback_data=buttons[i][1]),
            types.InlineKeyboardButton(buttons[i+1][0], callback_data=buttons[i+1][1])
        )
    
    # Add the last button if odd number
    if len(buttons) % 2 != 0:
        markup.row(types.InlineKeyboardButton(buttons[-1][0], callback_data=buttons[-1][1]))
    
    return markup

def admin_back_keyboard():
    """Create admin back keyboard"""
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🔙 رجوع للوحة التحكم", callback_data="admin_panel"))
    return markup

# ---------------------------
# USER FLOWS: BROWSING & NUMBERS - ENHANCED
# ---------------------------

def get_countries():
    """Get all countries from database"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id, name, flag, platform, activation_channel FROM countries ORDER BY name COLLATE NOCASE")
        rows = cur.fetchall()
        return rows
    except Exception as e:
        logger.error(f"Error getting countries: {e}")
        return []
    finally:
        conn.close()

def get_numbers_by_country_id(country_id):
    """Get numbers for specific country"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id, number, platform FROM numbers WHERE country_id = ?", (country_id,))
        rows = cur.fetchall()
        return rows
    except Exception as e:
        logger.error(f"Error getting numbers for country {country_id}: {e}")
        return []
    finally:
        conn.close()

def get_country_by_id(cid):
    """Get country by ID"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id, name, flag, platform, activation_channel FROM countries WHERE id = ?", (cid,))
        r = cur.fetchone()
        return r
    except Exception as e:
        logger.error(f"Error getting country {cid}: {e}")
        return None
    finally:
        conn.close()

def get_number_by_id(nid):
    """Get number by ID"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id, number, platform, country_id FROM numbers WHERE id = ?", (nid,))
        r = cur.fetchone()
        return r
    except Exception as e:
        logger.error(f"Error getting number {nid}: {e}")
        return None
    finally:
        conn.close()

def get_random_number_for_country(country_id):
    """Get random number for country"""
    rows = get_numbers_by_country_id(country_id)
    if not rows:
        return None
    return random.choice(rows)

def add_country(name, flag, platform="Telegram"):
    """Add new country"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO countries (name, flag, platform) VALUES (?, ?, ?)", (name, flag, platform))
        conn.commit()
        country_id = cur.lastrowid
        logger.info(f"Country added: {name} ({country_id})")
        return country_id
    except sqlite3.IntegrityError:
        logger.warning(f"Country already exists: {name}")
        return None
    except Exception as e:
        logger.error(f"Error adding country {name}: {e}")
        return None
    finally:
        conn.close()

def add_numbers(country_id, numbers_list, platform="Telegram"):
    """Add numbers to country"""
    conn = db_connect()
    cur = conn.cursor()
    added_count = 0
    try:
        for number in numbers_list:
            number_clean = number.strip()
            if number_clean:
                try:
                    cur.execute("INSERT INTO numbers (country_id, number, platform, added_by) VALUES (?, ?, ?, ?)", 
                               (country_id, number_clean, platform, ADMIN_ID))
                    added_count += 1
                except sqlite3.IntegrityError:
                    continue  # Skip duplicates
        
        conn.commit()
        logger.info(f"Added {added_count} numbers to country {country_id}")
        return added_count
    except Exception as e:
        logger.error(f"Error adding numbers to country {country_id}: {e}")
        return 0
    finally:
        conn.close()

def delete_number(number_id):
    """Delete number by ID"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM numbers WHERE id = ?", (number_id,))
        conn.commit()
        logger.info(f"Number deleted: {number_id}")
        return True
    except Exception as e:
        logger.error(f"Error deleting number {number_id}: {e}")
        return False
    finally:
        conn.close()

def delete_country(country_id):
    """Delete country by ID"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM countries WHERE id = ?", (country_id,))
        conn.commit()
        logger.info(f"Country deleted: {country_id}")
        return True
    except Exception as e:
        logger.error(f"Error deleting country {country_id}: {e}")
        return False
    finally:
        conn.close()

# ---------------------------
# STATISTICS FUNCTIONS - FIXED
# ---------------------------

def get_user_count():
    """Get total user count"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) as count FROM users")
        count = cur.fetchone()["count"]
        return count
    except Exception as e:
        logger.error(f"Error getting user count: {e}")
        return 0
    finally:
        conn.close()

def get_countries_count():
    """Get total countries count"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) as count FROM countries")
        count = cur.fetchone()["count"]
        return count
    except Exception as e:
        logger.error(f"Error getting countries count: {e}")
        return 0
    finally:
        conn.close()

def get_numbers_count():
    """Get total numbers count"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) as count FROM numbers")
        count = cur.fetchone()["count"]
        return count
    except Exception as e:
        logger.error(f"Error getting numbers count: {e}")
        return 0
    finally:
        conn.close()

def get_proofs_count():
    """Get total proofs count"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) as count FROM proofs")
        count = cur.fetchone()["count"]
        return count
    except Exception as e:
        logger.error(f"Error getting proofs count: {e}")
        return 0
    finally:
        conn.close()

def get_new_users_count():
    """Get new users count (last 24 hours)"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) as count FROM users WHERE DATE(joined_at) = DATE('now')")
        count = cur.fetchone()["count"]
        return count
    except Exception as e:
        logger.error(f"Error getting new users count: {e}")
        return 0
    finally:
        conn.close()

def get_avg_numbers_per_country():
    """Get average numbers per country"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) as total FROM numbers")
        total_numbers = cur.fetchone()["total"]
        cur.execute("SELECT COUNT(*) as total FROM countries")
        total_countries = cur.fetchone()["total"]
        
        if total_countries == 0:
            return 0
        return total_numbers / total_countries
    except Exception as e:
        logger.error(f"Error calculating average numbers per country: {e}")
        return 0
    finally:
        conn.close()

def get_today_proofs_count():
    """Get today's proofs count"""
    conn = db_connect()
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) as count FROM proofs WHERE DATE(posted_at) = DATE('now')")
        count = cur.fetchone()["count"]
        return count
    except Exception as e:
        logger.error(f"Error getting today's proofs count: {e}")
        return 0
    finally:
        conn.close()

# ---------------------------
# MANDATORY CHANNEL CHECKS - FIXED
# ---------------------------

def user_is_member_of_required_channels(user_id):
    """Check if user is member of all mandatory channels"""
    channels = list_mandatory_channels()
    if not channels:
        return True
        
    for ch in channels:
        try:
            member = bot.get_chat_member(ch, user_id)
            if member.status in ("member", "administrator", "creator"):
                continue
            else:
                logger.info(f"User {user_id} is not member of {ch}")
                return False
        except Exception as e:
            logger.error(f"Error checking channel membership for {ch}: {e}")
            return False
    return True

# ---------------------------
# USER HANDLERS - ENHANCED WITH BAN CHECK
# ---------------------------

@bot.message_handler(commands=['start', 'بدء'])
def handle_start(m):
    """Handle /start command - ENHANCED with ban check"""
    user = m.from_user
    
    # Check if user is banned
    if is_user_banned(user.id):
        safe_send(user.id, "❌ <b>تم حظرك من استخدام البوت!</b>\n\nللمزيد من المعلومات، تواصل مع الإدارة.")
        return
    
    add_user_if_not_exists(user)
    
    # Notify admin for new users (only if not banned)
    if not user_was_notified(user.id):
        try:
            admin_msg = f"""🆕 <b>مستخدم جديد</b>
            
👤 <b>الاسم:</b> {user.first_name} {user.last_name or ''}
📛 <b>اليوزر:</b> @{user.username or 'بدون'}
🆔 <b>الايدي:</b> <code>{user.id}</code>
⏰ <b>الوقت:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
            """
            safe_send(ADMIN_ID, admin_msg)
            mark_user_notified(user.id)
            insert_log(user.id, "first_start", f"{user.username or ''}")
            logger.info(f"New user notified: {user.id}")
        except Exception as e:
            logger.error(f"Error notifying admin about new user: {e}")
    
    # Create main menu
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("📲 احصل على رقم", callback_data="get_number"),
        types.InlineKeyboardButton("❓ المساعدة", callback_data="help_info")
    )
    
    if is_admin(user.id):
        markup.add(types.InlineKeyboardButton("🎛️ لوحة التحكم", callback_data="admin_panel"))
    
    safe_send(user.id, WELCOME_TEXT, reply_markup=markup)

@bot.message_handler(commands=['help', 'مساعدة'])
def handle_help(m):
    """Handle /help command"""
    safe_send(m.chat.id, HELP_TEXT)

@bot.message_handler(commands=['admin', 'تحكم'])
def handle_admin(m):
    """Handle /admin command - hidden from regular users"""
    if not is_admin(m.from_user.id):
        safe_send(m.chat.id, "❌ ليس لديك صلاحية الوصول لهذه اللوحة!")
        return
    
    show_admin_panel(m.from_user.id, m.chat.id)

def show_admin_panel(user_id, chat_id):
    """Show admin panel"""
    admin_menu = f"""🎛️ <b>لوحة تحكم المشرف - بوت أرقام مجانية</b>

🛠️ <i>إدارة البوت بالكامل من هنا</i>

📊 <b>الإحصائيات السريعة:</b>
• 👥 المستخدمين: <code>{get_user_count()}</code>
• 🌐 الدول: <code>{get_countries_count()}</code>
• 📞 الأرقام: <code>{get_numbers_count()}</code>
• ✅ الإثباتات: <code>{get_proofs_count()}</code>

👨‍💻 <b>المطور:</b> @GR_3D

🔧 <b>اختر الإعداد المطلوب:</b>
    """
    
    safe_send(chat_id, admin_menu, reply_markup=admin_main_keyboard())

# ---------------------------
# CALLBACK HANDLERS - ENHANCED
# ---------------------------

@bot.callback_query_handler(func=lambda c: c.data == "help_info")
def cb_help_info(cq):
    """Handle help info callback"""
    bot.answer_callback_query(cq.id)
    safe_send(cq.from_user.id, HELP_TEXT)

@bot.callback_query_handler(func=lambda c: c.data == "back_main")
def cb_back_main(cq):
    """Handle back to main callback"""
    user = cq.from_user
    
    # Check if user is banned
    if is_user_banned(user.id):
        bot.answer_callback_query(cq.id, "❌ تم حظرك من استخدام البوت!", show_alert=True)
        return
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("📲 احصل على رقم", callback_data="get_number"),
        types.InlineKeyboardButton("❓ المساعدة", callback_data="help_info")
    )
    
    if is_admin(user.id):
        markup.add(types.InlineKeyboardButton("🎛️ لوحة التحكم", callback_data="admin_panel"))
    
    if not safe_edit_message(WELCOME_TEXT, cq.message.chat.id, cq.message.message_id, markup):
        safe_send(cq.from_user.id, WELCOME_TEXT, reply_markup=markup)
    
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data == "get_number")
def cb_get_number(cq):
    """Handle get number callback"""
    uid = cq.from_user.id
    
    # Check if user is banned
    if is_user_banned(uid):
        bot.answer_callback_query(cq.id, "❌ تم حظرك من استخدام البوت!", show_alert=True)
        return
    
    countries = get_countries()
    
    if not countries:
        bot.answer_callback_query(cq.id, "❌ لا توجد دول متاحة حالياً!", show_alert=True)
        return
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    
    for country in countries:
        emoji = country['flag'] or '🏴'
        label = f"{emoji} {country['name']}"
        markup.add(types.InlineKeyboardButton(label, callback_data=f"country:{country['id']}"))
    
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="back_main"))
    
    if not safe_edit_message("🌍 <b>اختر الدولة المطلوبة:</b>", cq.message.chat.id, cq.message.message_id, markup):
        safe_send(uid, "🌍 <b>اختر الدولة المطلوبة:</b>", reply_markup=markup)
    
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data and c.data.startswith("country:"))
def cb_country_selected(cq):
    """Handle country selection callback - ENHANCED with custom activation channel"""
    uid = cq.from_user.id
    
    # Check if user is banned
    if is_user_banned(uid):
        bot.answer_callback_query(cq.id, "❌ تم حظرك من استخدام البوت!", show_alert=True)
        return
    
    country_id = int(cq.data.split(":")[1])
    
    # Check mandatory channels
    if not user_is_member_of_required_channels(uid):
        channels = list_mandatory_channels()
        if channels:
            markup = types.InlineKeyboardMarkup()
            for channel in channels:
                markup.add(types.InlineKeyboardButton(f"📢 انضم إلى {channel}", url=f"https://t.me/{channel.lstrip('@')}"))
            
            safe_send(uid, f"""🔒 <b>اشتراك مطلوب</b>
            
📢 يرجى الاشتراك في القنوات التالية أولاً:
{chr(10).join(f'• {ch}' for ch in channels)}

✅ بعد الاشتراك، اضغط /start للمتابعة.
            """, reply_markup=markup)
            bot.answer_callback_query(cq.id)
            return
    
    # Get random number for country
    num_row = get_random_number_for_country(country_id)
    if not num_row:
        bot.answer_callback_query(cq.id, "❌ لا توجد أرقام متاحة لهذه الدولة!", show_alert=True)
        return
    
    country = get_country_by_id(country_id)
    number_display = decorate_number(num_row["number"])
    platform = num_row["platform"] or "Telegram"
    
    # Get activation channel (country-specific or global)
    activation_channel = get_country_activation_channel(country_id)
    if not activation_channel:
        activation_channel = get_setting("activation_channel", ACTIVATION_CHANNEL_DEFAULT)
    
    # Update user browsing state
    BROWSE[uid] = {
        "country_id": country_id,
        "last_number_id": num_row["id"],
        "last_msg": (cq.message.chat.id, cq.message.message_id)
    }
    
    text = f"""🏴 <b>{country['name']}</b> {country['flag'] or '🌐'}

📞 <b>الرقم:</b> {number_display}
🖥️ <b>المنصة:</b> {platform}
📢 <b>قناة التفعيل:</b> {activation_channel}

💡 <i>اضغط على طلب الكود للانتقال إلى قناة التفعيل</i>
    """
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🔄 تغيير الرقم", callback_data="change_random"),
        types.InlineKeyboardButton("📩 طلب الكود", url=f"https://t.me/{activation_channel.lstrip('@')}")
    )
    markup.add(types.InlineKeyboardButton("✅ إثبات سحب", callback_data="submit_proof"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع للدول", callback_data="get_number"))
    
    if not safe_edit_message(text, cq.message.chat.id, cq.message.message_id, markup):
        sent = safe_send(uid, text, reply_markup=markup)
        if sent:
            BROWSE[uid]["last_msg"] = (sent.chat.id, sent.message_id)
    
    bot.answer_callback_query(cq.id)
    insert_log(uid, "view_number", f"country_id={country_id} number_id={num_row['id']}")

@bot.callback_query_handler(func=lambda c: c.data == "change_random")
def cb_change_random(cq):
    """Handle change random number callback"""
    uid = cq.from_user.id
    
    # Check if user is banned
    if is_user_banned(uid):
        bot.answer_callback_query(cq.id, "❌ تم حظرك من استخدام البوت!", show_alert=True)
        return
    
    user_state = BROWSE.get(uid)
    
    if not user_state:
        bot.answer_callback_query(cq.id, "❌ جلسة منتهية! اختر الدولة مرة أخرى.", show_alert=True)
        return
    
    country_id = user_state["country_id"]
    num_row = get_random_number_for_country(country_id)
    
    if not num_row:
        bot.answer_callback_query(cq.id, "❌ لا توجد أرقام متاحة!", show_alert=True)
        return
    
    country = get_country_by_id(country_id)
    number_display = decorate_number(num_row["number"])
    platform = num_row["platform"] or "Telegram"
    
    # Get activation channel (country-specific or global)
    activation_channel = get_country_activation_channel(country_id)
    if not activation_channel:
        activation_channel = get_setting("activation_channel", ACTIVATION_CHANNEL_DEFAULT)
    
    text = f"""🏴 <b>{country['name']}</b> {country['flag'] or '🌐'}

📞 <b>الرقم:</b> {number_display}
🖥️ <b>المنصة:</b> {platform}
📢 <b>قناة التفعيل:</b> {activation_channel}

💡 <i>اضغط على طلب الكود للانتقال إلى قناة التفعيل</i>
    """
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🔄 تغيير الرقم", callback_data="change_random"),
        types.InlineKeyboardButton("📩 طلب الكود", url=f"https://t.me/{activation_channel.lstrip('@')}")
    )
    markup.add(types.InlineKeyboardButton("✅ إثبات سحب", callback_data="submit_proof"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع للدول", callback_data="get_number"))
    
    last_msg = user_state.get("last_msg")
    if last_msg:
        if not safe_edit_message(text, last_msg[0], last_msg[1], markup):
            # If edit fails, send new message
            sent = safe_send(uid, text, reply_markup=markup)
            if sent:
                user_state["last_msg"] = (sent.chat.id, sent.message_id)
    else:
        sent = safe_send(uid, text, reply_markup=markup)
        if sent:
            user_state["last_msg"] = (sent.chat.id, sent.message_id)
    
    # Update state
    user_state["last_number_id"] = num_row["id"]
    BROWSE[uid] = user_state
    
    bot.answer_callback_query(cq.id, "🔄 تم تغيير الرقم بنجاح!")

@bot.callback_query_handler(func=lambda c: c.data == "submit_proof")
def cb_submit_proof(cq):
    """Handle submit proof callback"""
    uid = cq.from_user.id
    
    # Check if user is banned
    if is_user_banned(uid):
        bot.answer_callback_query(cq.id, "❌ تم حظرك من استخدام البوت!", show_alert=True)
        return
    
    user_state = BROWSE.get(uid)
    
    if not user_state:
        bot.answer_callback_query(cq.id, "❌ جلسة منتهية! اختر رقم أولاً.", show_alert=True)
        return
    
    AWAITING_PROOF[uid] = True
    
    safe_send(uid, """📥 <b>إرسال الإثبات</b>

🔢 أرسل الكود الذي استلمته الآن كرسالة نصية.

📝 <b>شروط الكود:</b>
• يجب أن يكون 6 أرقام أو أكثر
• أرقام فقط بدون رموز
• بدون رمز + أو مسافات

<i>ملاحظة: تأكد من أنك استخدمت الرقم المعروض مسبقاً.</i>
    """)
    
    bot.answer_callback_query(cq.id)

# ---------------------------
# PROOF FLOW - ENHANCED WITH VALIDATION
# ---------------------------

@bot.message_handler(commands=['proof', 'إثبات'])
def cmd_proof(m):
    """Handle /proof command"""
    uid = m.from_user.id
    
    # Check if user is banned
    if is_user_banned(uid):
        safe_send(uid, "❌ <b>تم حظرك من استخدام البوت!</b>")
        return
    
    user_state = BROWSE.get(uid)
    
    if not user_state:
        safe_send(uid, """❌ <b>خطأ في الإثبات</b>

⚠️ يرجى اختيار رقم أولاً باستخدام:
<code>احصل على رقم</code>

ثم استخدم زر «إثبات سحب» بعد استلام الكود.
        """)
        return
    
    AWAITING_PROOF[uid] = True
    
    safe_send(uid, """📥 <b>إرسال الإثبات</b>

🔢 أرسل الكود الذي استلمته الآن كرسالة نصية.

📝 <b>شروط الكود:</b>
• يجب أن يكون 6 أرقام أو أكثر
• أرقام فقط بدون رموز
• بدون رمز + أو مسافات

<i>ملاحظة: تأكد من أنك استخدمت الرقم المعروض مسبقاً.</i>
    """)

@bot.message_handler(func=lambda m: AWAITING_PROOF.get(m.from_user.id, False))
def handle_proof_submission(m):
    """Handle proof submission - ENHANCED with validation and country info"""
    uid = m.from_user.id
    
    # Check if user is banned
    if is_user_banned(uid):
        safe_send(uid, "❌ <b>تم حظرك من استخدام البوت!</b>")
        AWAITING_PROOF.pop(uid, None)
        return
    
    code = m.text.strip()
    
    # Validate proof code
    clean_code = validate_proof_code(code)
    if not clean_code:
        safe_send(uid, """❌ <b>كود غير صحيح!</b>

📝 <b>شروط الكود:</b>
• يجب أن يكون 6 أرقام أو أكثر
• أرقام فقط بدون رموز
• بدون رمز + أو مسافات

🔢 <b>أمثلة صحيحة:</b>
<code>123456</code>
<code>1234567</code>
<code>12345678</code>

أعد إرسال الكود الصحيح:""")
        return
    
    user_state = BROWSE.get(uid)
    if not user_state:
        safe_send(uid, "❌ جلسة منتهية! اختر رقم جديد أولاً.")
        AWAITING_PROOF.pop(uid, None)
        return
    
    nid = user_state.get("last_number_id")
    nrow = get_number_by_id(nid)
    
    if not nrow:
        safe_send(uid, "❌ الرقم غير متوفر!")
        AWAITING_PROOF.pop(uid, None)
        return
    
    platform = nrow["platform"] or "Telegram"
    number_shown = nrow["number"]
    country = get_country_by_id(user_state["country_id"])
    
    if not country:
        safe_send(uid, "❌ معلومات الدولة غير متوفرة!")
        AWAITING_PROOF.pop(uid, None)
        return
    
    # Save proof to database
    conn = db_connect()
    cur = conn.cursor()
    cur.execute("INSERT INTO proofs (user_id, number, platform, code, country_name) VALUES (?,?,?,?,?)", 
                (uid, number_shown, platform, clean_code, country['name']))
    conn.commit()
    conn.close()
    
    proof_channel = get_setting("proof_channel", PROOF_CHANNEL_DEFAULT)
    
    # Format enhanced proof message
    proof_message = format_proof_message(
        user=m.from_user,
        number=number_shown,
        platform=platform,
        code=clean_code,
        country_name=country['name'],
        country_flag=country['flag'] or '🏴'
    )
    
    try:
        # Add bot button to proof message
        markup = types.InlineKeyboardMarkup()
        bot_username = get_bot_username()
        markup.add(types.InlineKeyboardButton("🚀 ابدأ باستخدام البوت", url=f"https://t.me/{bot_username}"))
        
        bot.send_message(proof_channel, proof_message, reply_markup=markup)
        safe_send(uid, """✅ <b>تم إرسال الإثبات بنجاح!</b>

📢 تم نشر الإثبات في قناة الإثباتات الرسمية.

🎉 <i>شكراً لاستخدامك البوت!</i>

👨‍💻 <b>المطور:</b> @GR_3D
        """)
        insert_log(uid, "submit_proof", f"country={country['name']} code={clean_code}")
        logger.info(f"Proof submitted by user {uid} for country {country['name']}")
    except Exception as e:
        safe_send(uid, "❌ حدث خطأ أثناء نشر الإثبات! يرجى التواصل مع المشرف.")
        insert_log(uid, "proof_failed", str(e))
        logger.error(f"Error publishing proof: {e}")
    
    AWAITING_PROOF.pop(uid, None)

# ---------------------------
# ADMIN PANEL HANDLERS - ENHANCED
# ---------------------------

@bot.callback_query_handler(func=lambda c: c.data == "admin_panel")
def cb_admin_panel(cq):
    """Handle admin panel callback"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    show_admin_panel(cq.from_user.id, cq.message.chat.id)
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data == "adm_help")
def cb_admin_help(cq):
    """Handle admin help callback"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    safe_send(cq.from_user.id, ADMIN_HELP_TEXT)
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data.startswith('adm_'))
def handle_admin_actions(cq):
    """Handle all admin actions"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    action = cq.data
    
    if action == "adm_stats":
        show_admin_stats(cq)
    elif action == "adm_list_proofs":
        show_proofs_list(cq)
    elif action == "adm_add_country":
        start_add_country(cq)
    elif action == "adm_add_numbers":
        start_add_numbers(cq)
    elif action == "adm_delete_numbers":
        start_delete_numbers(cq)
    elif action == "adm_manage_countries":
        show_manage_countries(cq)
    elif action == "adm_set_activation":
        start_set_activation_channel(cq)
    elif action == "adm_set_proof":
        start_set_proof_channel(cq)
    elif action == "adm_manage_channels":
        show_manage_channels(cq)
    elif action == "adm_broadcast":
        start_broadcast(cq)
    elif action == "adm_advertisements":
        cb_advertisements(cq)
    elif action == "adm_ban_user":
        cb_ban_user(cq)
    else:
        bot.answer_callback_query(cq.id, "🛠️ الخاصية قيد التطوير!")

# ---------------------------
# ADMIN COUNTRY MANAGEMENT - ENHANCED WITH PLATFORM
# ---------------------------

def start_add_country(cq):
    """Start add country workflow"""
    ADMIN_STATE[cq.from_user.id] = {"action": "add_country", "step": 1}
    safe_send(cq.from_user.id, "🌍 <b>إضافة دولة جديدة</b>\n\nأرسل اسم الدولة:")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "add_country" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_country_name(m):
    """Handle country name input"""
    user_id = m.from_user.id
    ADMIN_STATE[user_id]["country_name"] = m.text
    ADMIN_STATE[user_id]["step"] = 2
    safe_send(user_id, "🎌 الآن أرسل الإيموجي أو العلم للدولة (مثال: 🇺🇸):")

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "add_country" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 2)
def handle_country_flag(m):
    """Handle country flag input"""
    user_id = m.from_user.id
    ADMIN_STATE[user_id]["country_flag"] = m.text
    ADMIN_STATE[user_id]["step"] = 3
    safe_send(user_id, "🖥️ الآن أرسل منصة التفعيل (مثال: Telegram, WhatsApp, etc.):")

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "add_country" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 3)
def handle_country_platform(m):
    """Handle country platform input"""
    user_id = m.from_user.id
    country_name = ADMIN_STATE[user_id]["country_name"]
    flag = ADMIN_STATE[user_id]["country_flag"]
    platform = m.text

    country_id = add_country(country_name, flag, platform)
    if country_id:
        safe_send(user_id, f"✅ <b>تم إضافة الدولة بنجاح!</b>\n\n🏴 {flag} {country_name}\n🖥️ المنصة: {platform}\n🆔 الرقم: <code>{country_id}</code>")
        insert_log(user_id, "add_country", f"{country_name} {flag} {platform}")
    else:
        safe_send(user_id, "❌ <b>خطأ في إضافة الدولة!</b>\nربما الدولة موجودة مسبقاً.")
    
    ADMIN_STATE.pop(user_id, None)

# ---------------------------
# ADMIN NUMBERS MANAGEMENT - FIXED
# ---------------------------

def start_add_numbers(cq):
    """Start add numbers workflow"""
    countries = get_countries()
    if not countries:
        bot.answer_callback_query(cq.id, "❌ لا توجد دول! أضف دولة أولاً.", show_alert=True)
        return
    
    markup = types.InlineKeyboardMarkup()
    for country in countries:
        markup.add(types.InlineKeyboardButton(f"{country['flag']} {country['name']} ({country['platform']})", callback_data=f"add_num_country:{country['id']}"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel"))
    
    safe_edit_message("🌍 <b>اختر الدولة لإضافة الأرقام:</b>", cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data.startswith("add_num_country:"))
def handle_add_numbers_country(cq):
    """Handle country selection for adding numbers"""
    country_id = int(cq.data.split(":")[1])
    ADMIN_STATE[cq.from_user.id] = {"action": "add_numbers", "step": 1, "country_id": country_id}
    
    country = get_country_by_id(country_id)
    safe_send(cq.from_user.id, f"📞 <b>إضافة أرقام للدولة:</b> {country['flag']} {country['name']}\n🖥️ <b>المنصة:</b> {country['platform']}\n\nأرسل الأرقام (رقم في كل سطر):")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "add_numbers" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_numbers_input(m):
    """Handle numbers input"""
    user_id = m.from_user.id
    numbers = m.text.strip().split('\n')
    country_id = ADMIN_STATE[user_id]["country_id"]
    country = get_country_by_id(country_id)
    
    added_count = add_numbers(country_id, numbers, country['platform'])
    
    safe_send(user_id, f"✅ <b>تم إضافة {added_count} رقم للدولة:</b>\n{country['flag']} {country['name']}\n🖥️ <b>المنصة:</b> {country['platform']}")
    insert_log(user_id, "add_numbers", f"country_id={country_id} count={added_count}")
    
    ADMIN_STATE.pop(user_id, None)

def start_delete_numbers(cq):
    """Start delete numbers workflow"""
    countries = get_countries()
    if not countries:
        bot.answer_callback_query(cq.id, "❌ لا توجد دول! أضف دولة أولاً.", show_alert=True)
        return
    
    markup = types.InlineKeyboardMarkup()
    for country in countries:
        numbers_count = len(get_numbers_by_country_id(country['id']))
        markup.add(types.InlineKeyboardButton(f"{country['flag']} {country['name']} ({numbers_count})", callback_data=f"del_num_country:{country['id']}"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel"))
    
    safe_edit_message("🗑️ <b>اختر الدولة لحذف الأرقام:</b>", cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data.startswith("del_num_country:"))
def handle_delete_numbers_country(cq):
    """Handle country selection for deleting numbers"""
    country_id = int(cq.data.split(":")[1])
    numbers = get_numbers_by_country_id(country_id)
    
    if not numbers:
        bot.answer_callback_query(cq.id, "❌ لا توجد أرقام في هذه الدولة!", show_alert=True)
        return
    
    country = get_country_by_id(country_id)
    markup = types.InlineKeyboardMarkup()
    
    for num in numbers:
        markup.add(types.InlineKeyboardButton(f"📞 {num['number']}", callback_data=f"delete_number:{num['id']}"))
    
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="adm_delete_numbers"))
    
    safe_edit_message(f"🗑️ <b>اختر رقم للحذف من:</b> {country['flag']} {country['name']}", cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data.startswith("delete_number:"))
def handle_delete_number(cq):
    """Handle number deletion"""
    number_id = int(cq.data.split(":")[1])
    delete_number(number_id)
    bot.answer_callback_query(cq.id, "✅ تم حذف الرقم!")
    safe_delete_message(cq.message.chat.id, cq.message.message_id)
    start_delete_numbers(cq)

# ---------------------------
# ADMIN COUNTRIES MANAGEMENT - ENHANCED WITH ACTIVATION CHANNEL
# ---------------------------

def show_manage_countries(cq):
    """Show countries management interface"""
    countries = get_countries()
    if not countries:
        safe_edit_message("❌ <b>لا توجد دول مضافة!</b>", cq.message.chat.id, cq.message.message_id)
        bot.answer_callback_query(cq.id)
        return
    
    markup = types.InlineKeyboardMarkup()
    for country in countries:
        numbers_count = len(get_numbers_by_country_id(country['id']))
        markup.add(types.InlineKeyboardButton(f"{country['flag']} {country['name']} ({numbers_count})", callback_data=f"manage_country:{country['id']}"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel"))
    
    safe_edit_message("🌍 <b>إدارة الدول:</b>", cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data.startswith("manage_country:"))
def handle_manage_country(cq):
    """Handle country management - ENHANCED with activation channel"""
    country_id = int(cq.data.split(":")[1])
    country = get_country_by_id(country_id)
    numbers_count = len(get_numbers_by_country_id(country_id))
    activation_channel = get_country_activation_channel(country_id) or "استخدام القناة العامة"
    
    text = f"""🌍 <b>إدارة الدولة:</b>

🏴 <b>الاسم:</b> {country['flag']} {country['name']}
🖥️ <b>المنصة:</b> {country['platform']}
📞 <b>عدد الأرقام:</b> <code>{numbers_count}</code>
📢 <b>قناة التفعيل:</b> {activation_channel}
🆔 <b>الرقم:</b> <code>{country_id}</code>
    """
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📢 تعيين قناة تفعيل", callback_data=f"set_country_channel:{country_id}"))
    markup.add(types.InlineKeyboardButton("🗑️ حذف الدولة", callback_data=f"delete_country:{country_id}"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="adm_manage_countries"))
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data.startswith("delete_country:"))
def handle_delete_country(cq):
    """Handle country deletion"""
    country_id = int(cq.data.split(":")[1])
    delete_country(country_id)
    bot.answer_callback_query(cq.id, "✅ تم حذف الدولة!")
    show_manage_countries(cq)

# ---------------------------
# COUNTRY ACTIVATION CHANNEL MANAGEMENT - NEW
# ---------------------------

@bot.callback_query_handler(func=lambda c: c.data.startswith("set_country_channel:"))
def cb_set_country_channel(cq):
    """Handle set country activation channel"""
    country_id = int(cq.data.split(":")[1])
    ADMIN_STATE[cq.from_user.id] = {"action": "set_country_channel", "step": 1, "country_id": country_id}
    
    country = get_country_by_id(country_id)
    current_channel = get_country_activation_channel(country_id)
    
    safe_send(cq.from_user.id, f"""📢 <b>تعيين قناة تفعيل للدولة</b>

🏴 <b>الدولة:</b> {country['flag']} {country['name']}
📢 <b>القناة الحالية:</b> {current_channel or 'غير محددة'}

أرسل يوزر القناة الجديدة (مثال: @channel):""")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "set_country_channel" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_country_channel_input(m):
    """Handle country channel input"""
    user_id = m.from_user.id
    country_id = ADMIN_STATE[user_id]["country_id"]
    channel = m.text.strip()
    
    if update_country_activation_channel(country_id, channel):
        country = get_country_by_id(country_id)
        safe_send(user_id, f"✅ <b>تم تعيين قناة التفعيل للدولة:</b>\n\n🏴 {country['flag']} {country['name']}\n📢 {channel}")
    else:
        safe_send(user_id, "❌ <b>خطأ في تعيين قناة التفعيل!</b>")
    
    ADMIN_STATE.pop(user_id, None)

# ---------------------------
# ADMIN CHANNELS MANAGEMENT - FIXED
# ---------------------------

def start_set_activation_channel(cq):
    """Start set activation channel workflow"""
    ADMIN_STATE[cq.from_user.id] = {"action": "set_activation_channel", "step": 1}
    current = get_setting("activation_channel", ACTIVATION_CHANNEL_DEFAULT)
    safe_send(cq.from_user.id, f"🔗 <b>تعيين قناة التفعيلات</b>\n\nالقناة الحالية: {current}\n\nأرسل يوزر القناة الجديدة (مثال: @channel):")
    bot.answer_callback_query(cq.id)

def start_set_proof_channel(cq):
    """Start set proof channel workflow"""
    ADMIN_STATE[cq.from_user.id] = {"action": "set_proof_channel", "step": 1}
    current = get_setting("proof_channel", PROOF_CHANNEL_DEFAULT)
    safe_send(cq.from_user.id, f"📢 <b>تعيين قناة الإثباتات</b>\n\nالقناة الحالية: {current}\n\nأرسل يوزر القناة الجديدة (مثال: @channel):")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") in ["set_activation_channel", "set_proof_channel"] and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_channel_setting(m):
    """Handle channel setting input"""
    user_id = m.from_user.id
    action = ADMIN_STATE[user_id]["action"]
    channel = m.text.strip()
    
    if action == "set_activation_channel":
        set_setting("activation_channel", channel)
        safe_send(user_id, f"✅ <b>تم تعيين قناة التفعيلات:</b>\n{channel}")
        insert_log(user_id, "set_activation_channel", channel)
    else:
        set_setting("proof_channel", channel)
        safe_send(user_id, f"✅ <b>تم تعيين قناة الإثباتات:</b>\n{channel}")
        insert_log(user_id, "set_proof_channel", channel)
    
    ADMIN_STATE.pop(user_id, None)

def show_manage_channels(cq):
    """Show channels management interface"""
    channels = list_mandatory_channels()
    
    text = "🔒 <b>القنوات الإجبارية:</b>\n\n"
    if channels:
        for i, channel in enumerate(channels, 1):
            text += f"{i}. {channel}\n"
    else:
        text += "❌ لا توجد قنوات إجبارية\n"
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("➕ إضافة قناة", callback_data="add_mandatory_channel"))
    if channels:
        markup.add(types.InlineKeyboardButton("🗑️ حذف قناة", callback_data="remove_mandatory_channel"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel"))
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data == "add_mandatory_channel")
def start_add_mandatory_channel(cq):
    """Start add mandatory channel workflow"""
    ADMIN_STATE[cq.from_user.id] = {"action": "add_mandatory_channel", "step": 1}
    safe_send(cq.from_user.id, "➕ <b>إضافة قناة إجبارية</b>\n\nأرسل يوزر القناة (مثال: @channel):")
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data == "remove_mandatory_channel")
def start_remove_mandatory_channel(cq):
    """Start remove mandatory channel workflow"""
    channels = list_mandatory_channels()
    if not channels:
        bot.answer_callback_query(cq.id, "❌ لا توجد قنوات!", show_alert=True)
        return
    
    markup = types.InlineKeyboardMarkup()
    for channel in channels:
        markup.add(types.InlineKeyboardButton(channel, callback_data=f"remove_channel:{channel}"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="adm_manage_channels"))
    
    safe_edit_message("🗑️ <b>اختر قناة للحذف:</b>", cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "add_mandatory_channel" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_add_mandatory_channel(m):
    """Handle add mandatory channel input"""
    user_id = m.from_user.id
    channel = m.text.strip()
    add_mandatory_channel(channel)
    safe_send(user_id, f"✅ <b>تم إضافة القناة الإجبارية:</b>\n{channel}")
    ADMIN_STATE.pop(user_id, None)

@bot.callback_query_handler(func=lambda c: c.data.startswith("remove_channel:"))
def handle_remove_channel(cq):
    """Handle channel removal"""
    channel = cq.data.split(":")[1]
    remove_mandatory_channel(channel)
    bot.answer_callback_query(cq.id, "✅ تم حذف القناة!")
    show_manage_channels(cq)

# ---------------------------
# ADMIN BROADCAST - FIXED
# ---------------------------

def start_broadcast(cq):
    """Start broadcast workflow"""
    ADMIN_STATE[cq.from_user.id] = {"action": "broadcast", "step": 1}
    safe_send(cq.from_user.id, "📢 <b>الإذاعة للمستخدمين</b>\n\nأرسل الرسالة التي تريد إذاعتها:")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "broadcast" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_broadcast_message(m):
    """Handle broadcast message input"""
    user_id = m.from_user.id
    message = m.text
    
    # Confirm broadcast
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("✅ نعم، قم بالإذاعة", callback_data="confirm_broadcast"))
    markup.add(types.InlineKeyboardButton("❌ إلغاء", callback_data="admin_panel"))
    
    ADMIN_STATE[user_id]["broadcast_message"] = message
    ADMIN_STATE[user_id]["step"] = 2
    
    safe_send(user_id, f"📢 <b>تأكيد الإذاعة</b>\n\nالرسالة:\n{message}\n\nعدد المستخدمين: <code>{get_user_count()}</code>\n\nهل تريد متابعة الإذاعة؟", reply_markup=markup)

@bot.callback_query_handler(func=lambda c: c.data == "confirm_broadcast")
def handle_confirm_broadcast(cq):
    """Handle broadcast confirmation"""
    user_id = cq.from_user.id
    if user_id not in ADMIN_STATE or "broadcast_message" not in ADMIN_STATE[user_id]:
        bot.answer_callback_query(cq.id, "❌ خطأ في البيانات!")
        return
    
    message = ADMIN_STATE[user_id]["broadcast_message"]
    
    # Get all users (excluding banned ones)
    conn = db_connect()
    cur = conn.cursor()
    cur.execute("SELECT id FROM users WHERE banned = 0")
    users = cur.fetchall()
    conn.close()
    
    success = 0
    failed = 0
    
    safe_send(user_id, f"🔄 <b>جاري الإذاعة...</b>\n\nالمستلمين: <code>{len(users)}</code>")
    
    for user in users:
        try:
            safe_send(user["id"], f"📢 <b>إذاعة من الإدارة:</b>\n\n{message}\n\n👨‍💻 <b>المطور:</b> @GR_3D")
            success += 1
        except Exception:
            failed += 1
        time.sleep(0.1)  # Avoid Telegram rate limits
    
    safe_send(user_id, f"✅ <b>تمت الإذاعة بنجاح!</b>\n\n✅ الناجحة: <code>{success}</code>\n❌ الفاشلة: <code>{failed}</code>")
    insert_log(user_id, "broadcast", f"success={success} failed={failed}")
    
    ADMIN_STATE.pop(user_id, None)
    bot.answer_callback_query(cq.id)

# ---------------------------
# NEW ADVERTISEMENTS SYSTEM
# ---------------------------

@bot.callback_query_handler(func=lambda c: c.data == "adm_advertisements")
def cb_advertisements(cq):
    """Handle advertisements callback"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("➕ إنشاء إعلان جديد", callback_data="adm_create_ad"))
    markup.add(types.InlineKeyboardButton("📋 قائمة الإعلانات", callback_data="adm_list_ads"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel"))
    
    safe_edit_message("🪧 <b>نظام الإعلانات</b>\n\nاختر الإجراء المطلوب:", cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

@bot.callback_query_handler(func=lambda c: c.data == "adm_create_ad")
def cb_create_ad(cq):
    """Handle create advertisement callback"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    ADMIN_STATE[cq.from_user.id] = {"action": "create_ad", "step": 1}
    safe_send(cq.from_user.id, "🪧 <b>إنشاء إعلان جديد</b>\n\nأرسل عنوان الإعلان:")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "create_ad" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_ad_title(m):
    """Handle advertisement title input"""
    user_id = m.from_user.id
    ADMIN_STATE[user_id]["ad_title"] = m.text
    ADMIN_STATE[user_id]["step"] = 2
    safe_send(user_id, "📝 الآن أرسل محتوى الإعلان:")

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "create_ad" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 2)
def handle_ad_content(m):
    """Handle advertisement content input"""
    user_id = m.from_user.id
    title = ADMIN_STATE[user_id]["ad_title"]
    content = m.text

    ad_id = create_advertisement(title, content, user_id)
    if ad_id:
        # Confirm sending
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("✅ نعم، أرسل الإعلان", callback_data=f"adm_send_ad:{ad_id}"))
        markup.add(types.InlineKeyboardButton("❌ لا، احفظ فقط", callback_data="adm_advertisements"))
        
        safe_send(user_id, f"""🪧 <b>تم إنشاء الإعلان بنجاح!</b>

📌 <b>العنوان:</b> {title}
📝 <b>المحتوى:</b> {content}

هل تريد إرسال الإعلان الآن لجميع المستخدمين؟
        """, reply_markup=markup)
    else:
        safe_send(user_id, "❌ <b>خطأ في إنشاء الإعلان!</b>")
    
    ADMIN_STATE.pop(user_id, None)

@bot.callback_query_handler(func=lambda c: c.data.startswith("adm_send_ad:"))
def cb_send_advertisement(cq):
    """Handle send advertisement"""
    ad_id = int(cq.data.split(":")[1])
    
    # Get advertisement details
    conn = db_connect()
    cur = conn.cursor()
    cur.execute("SELECT * FROM advertisements WHERE id = ?", (ad_id,))
    ad = cur.fetchone()
    conn.close()
    
    if not ad:
        bot.answer_callback_query(cq.id, "❌ الإعلان غير موجود!")
        return
    
    # Get all users (excluding banned ones)
    conn = db_connect()
    cur = conn.cursor()
    cur.execute("SELECT id FROM users WHERE banned = 0")
    users = cur.fetchall()
    conn.close()
    
    success = 0
    failed = 0
    
    safe_send(cq.from_user.id, f"🔄 <b>جاري إرسال الإعلان...</b>\n\nالمستلمين: <code>{len(users)}</code>")
    
    for user in users:
        try:
            # Send advertisement without admin header
            message_text = f"""🪧 <b>{ad['title']}</b>

{ad['content']}

👨‍💻 <b>المطور:</b> @GR_3D
            """
            safe_send(user["id"], message_text)
            success += 1
        except Exception:
            failed += 1
        time.sleep(0.1)  # Avoid Telegram rate limits
    
    # Update sent count
    update_advertisement_sent_count(ad_id, success)
    
    safe_send(cq.from_user.id, f"""✅ <b>تم إرسال الإعلان بنجاح!</b>

📌 <b>العنوان:</b> {ad['title']}
✅ <b>المرسل لهم:</b> <code>{success}</code>
❌ <b>الفاشلة:</b> <code>{failed}</code>
    """)
    insert_log(cq.from_user.id, "send_advertisement", f"ad_id={ad_id} success={success} failed={failed}")
    
    bot.answer_callback_query(cq.id)

# ---------------------------
# USER BAN MANAGEMENT - NEW
# ---------------------------

@bot.callback_query_handler(func=lambda c: c.data == "adm_ban_user")
def cb_ban_user(cq):
    """Handle ban user callback"""
    if not is_admin(cq.from_user.id):
        bot.answer_callback_query(cq.id, "❌ صلاحية غير كافية!", show_alert=True)
        return
    
    ADMIN_STATE[cq.from_user.id] = {"action": "ban_user", "step": 1}
    safe_send(cq.from_user.id, "👤 <b>حظر مستخدم</b>\n\nأرسل أي دي المستخدم الذي تريد حظره:")
    bot.answer_callback_query(cq.id)

@bot.message_handler(func=lambda m: ADMIN_STATE.get(m.from_user.id, {}).get("action") == "ban_user" and ADMIN_STATE.get(m.from_user.id, {}).get("step") == 1)
def handle_ban_user(m):
    """Handle ban user input"""
    user_id = m.from_user.id
    target_user_id = m.text.strip()
    
    try:
        target_user_id = int(target_user_id)
        if ban_user(target_user_id):
            safe_send(user_id, f"✅ <b>تم حظر المستخدم بنجاح!</b>\n\n🆔 <b>الايدي:</b> <code>{target_user_id}</code>")
        else:
            safe_send(user_id, "❌ <b>خطأ في حظر المستخدم!</b>")
    except ValueError:
        safe_send(user_id, "❌ <b>رقم مستخدم غير صحيح!</b>\n\nيجب أن يكون رقماً صحيحاً.")
    
    ADMIN_STATE.pop(user_id, None)

# ---------------------------
# ADMIN STATISTICS & PROOFS - ENHANCED
# ---------------------------

def show_admin_stats(cq):
    """Show admin statistics"""
    stats_text = f"""📊 <b>إحصائيات بوت أرقام مجانية المفصلة</b>

👥 <b>المستخدمين:</b>
• 📈 الإجمالي: <code>{get_user_count()}</code>
• 🔔 الجدد: <code>{get_new_users_count()}</code>

🌐 <b>الدول والأرقام:</b>
• 🗺️ الدول: <code>{get_countries_count()}</code>
• 📞 الأرقام: <code>{get_numbers_count()}</code>
• 📊 المتوسط: <code>{get_avg_numbers_per_country():.1f}</code>

✅ <b>الإثباتات:</b>
• 📨 الإجمالي: <code>{get_proofs_count()}</code>
• 📅 اليوم: <code>{get_today_proofs_count()}</code>

⚙️ <b>الإعدادات:</b>
• 📢 قنوات إجبارية: <code>{len(list_mandatory_channels())}</code>
• 🔗 قناة التفعيل: <code>{get_setting('activation_channel', 'غير محددة')}</code>
• 📋 قناة الإثبات: <code>{get_setting('proof_channel', 'غير محددة')}</code>

👨‍💻 <b>المطور:</b> @GR_3D
    """
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🔄 تحديث", callback_data="adm_stats"))
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel"))
    
    safe_edit_message(stats_text, cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

def show_proofs_list(cq):
    """Show proofs list"""
    conn = db_connect()
    cur = conn.cursor()
    cur.execute("""
        SELECT p.*, u.username, u.first_name 
        FROM proofs p 
        LEFT JOIN users u ON p.user_id = u.id 
        ORDER BY p.posted_at DESC 
        LIMIT 10
    """)
    proofs = cur.fetchall()
    conn.close()
    
    if not proofs:
        text = "❌ <b>لا توجد إثباتات حالياً</b>"
    else:
        text = "📋 <b>آخر 10 إثباتات:</b>\n\n"
        for proof in proofs:
            username = proof['username'] or proof['first_name'] or 'مجهول'
            masked_number = f"{proof['number'][:3]}...{proof['number'][-2:]}" if proof['number'] and len(proof['number']) >= 5 else "***"
            time = proof['posted_at'][:16] if proof['posted_at'] else "غير معروف"
            country = proof['country_name'] or "غير محدد"
            
            text += f"""• 👤 {username}
   🏴 {country}
   📞 {masked_number} | 🖥️ {proof['platform']}
   🔢 {proof['code']} | ⏰ {time}
   
"""
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🔙 رجوع", callback_data="admin_panel"))
    
    safe_edit_message(text, cq.message.chat.id, cq.message.message_id, markup)
    bot.answer_callback_query(cq.id)

# ---------------------------
# ERROR HANDLING & CLEANUP - ENHANCED
# ---------------------------

@bot.message_handler(func=lambda message: True)
def handle_other_messages(m):
    """Handle other messages"""
    if m.text and not m.text.startswith('/'):
        if AWAITING_PROOF.get(m.from_user.id):
            return
        
        # Check if user is banned
        if is_user_banned(m.from_user.id):
            return
        
        # Ignore /admin command from regular users
        if m.text.startswith('/admin'):
            if not is_admin(m.from_user.id):
                return
        
        safe_send(m.chat.id, """🤖 <b>بوت أرقام مجانية</b>

💡 لم أفهم رسالتك! يمكنك استخدام:

• /start - بدء البوت
• /help - المساعدة

👨‍💻 <b>المطور:</b> @GR_3D

🎯 أو استخدم الأزرار في القائمة أدناه.
        """)

def cleanup_old_sessions():
    """Clean up old sessions"""
    global BROWSE, AWAITING_PROOF, ADMIN_STATE
    
    current_time = time.time()
    
    # Clean BROWSE sessions older than 1 hour
    to_remove = []
    for user_id, state in BROWSE.items():
        if "timestamp" in state and current_time - state["timestamp"] > 3600:
            to_remove.append(user_id)
    
    for user_id in to_remove:
        BROWSE.pop(user_id, None)
    
    # Clean AWAITING_PROOF sessions older than 30 minutes
    to_remove = []
    for user_id, timestamp in AWAITING_PROOF.items():
        if current_time - timestamp > 1800:
            to_remove.append(user_id)
    
    for user_id in to_remove:
        AWAITING_PROOF.pop(user_id, None)
    
    # Clean ADMIN_STATE sessions older than 1 hour
    to_remove = []
    for user_id, state in ADMIN_STATE.items():
        if "timestamp" in state and current_time - state["timestamp"] > 3600:
            to_remove.append(user_id)
    
    for user_id in to_remove:
        ADMIN_STATE.pop(user_id, None)
    
    logger.info("Session cleanup completed")

# ---------------------------
# BOT STARTUP - ENHANCED
# ---------------------------

def start_bot():
    """Start the bot with enhanced error handling"""
    logger.info("🎉 Starting بوت أرقام مجانية...")
    
    try:
        bot_info = bot.get_me()
        logger.info(f"🤖 Bot Username: @{bot_info.username}")
        logger.info(f"👑 Admin ID: {ADMIN_ID}")
        logger.info(f"👨‍💻 Developer: @GR_3D")
        logger.info("📊 Database initialized successfully")
    except Exception as e:
        logger.error(f"❌ Error during bot startup: {e}")
        return
    
    logger.info("✅ Bot is now running...")
    
    def periodic_cleanup():
        """Periodic cleanup task"""
        while True:
            try:
                time.sleep(3600)  # Run every hour
                cleanup_old_sessions()
            except Exception as e:
                logger.error(f"Error in periodic cleanup: {e}")
    
    # Start cleanup thread
    cleanup_thread = threading.Thread(target=periodic_cleanup, daemon=True)
    cleanup_thread.start()
    
    # Start bot polling with error handling
    while True:
        try:
            logger.info("Starting bot polling...")
            bot.polling(none_stop=True, timeout=60)
        except Exception as e:
            logger.error(f"Bot polling error: {e}")
            logger.info("Restarting bot in 10 seconds...")
            time.sleep(10)

if __name__ == "__main__":
    start_bot()