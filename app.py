import os
from functools import wraps
from datetime import datetime,timedelta
import psycopg2
from psycopg2 import Error
import telebot
from telebot import types


BOT_TOKEN = os.getenv("9294344844:AAGhKwErxdwyvl64Kcat8hy2EmVSEqHLXJU")
DB_URI = os.getenv("postgresql://Online_shop_owner:npg_PHn4x7XFkYIq@ep-hidden-truth-bowi8s0y-pooler.c-11.us-east-2.aws.neon.tech/Online_shop?sslmode=require&channel_binding=require")
ADMIN_USERNAME = os.getenv("Amir")
ADMIN_PASSWORD = os.getenv("1234")

if not BOT_TOKEN:
    raise RuntimeError("متغیر BOT_TOKEN تنظیم نشده است.")
if not DB_URI:
    raise RuntimeError("متغیر DB_URI تنظیم نشده است.")

bot = telebot.TeleBot(BOT_TOKEN)
admin_sessions = set()


def get_db_connection():
    try:
        return psycopg2.connect(DB_URI)
    except Error as error:
        print(f"خطا در اتصال به پایگاه داده: {error}")
        return None


def create_tables():
    conn = get_db_connection()
    if conn is None:
        return

    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS users (
                        id SERIAL PRIMARY KEY,
                        telegram_id BIGINT UNIQUE NOT NULL,
                        full_name VARCHAR(150) NOT NULL,
                        phone VARCHAR(30),
                        email VARCHAR(150),
                        address TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        is_active BOOLEAN DEFAULT TRUE
                    )
                """)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS products (
                        id SERIAL PRIMARY KEY,
                        name VARCHAR(150) NOT NULL,
                        description TEXT,
                        price NUMERIC(12, 2) NOT NULL CHECK (price >= 0),
                        stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
                        is_active BOOLEAN DEFAULT TRUE,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS orders (
                        id SERIAL PRIMARY KEY,
                        user_id INTEGER NOT NULL REFERENCES users(id),
                        order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        status VARCHAR(20) NOT NULL DEFAULT 'ثبت شده'
                            CHECK (status IN ('ثبت شده', 'در حال پردازش', 'ارسال شده', 'تحویل شده', 'لغو شده')),
                        total_amount NUMERIC(14, 2) NOT NULL DEFAULT 0
                            CHECK (total_amount >= 0)
                    )
                """)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS order_items (
                        id SERIAL PRIMARY KEY,
                        order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
                        product_id INTEGER NOT NULL REFERENCES products(id),
                        quantity INTEGER NOT NULL CHECK (quantity > 0),
                        unit_price NUMERIC(12, 2) NOT NULL CHECK (unit_price >= 0)
                    )
                """)
        print("جداول فروشگاه با موفقیت ایجاد یا بررسی شدند.")
    except Error as error:
        print(f"خطا در ایجاد جداول: {error}")
    finally:
        conn.close()


def is_admin(chat_id):
    return chat_id in admin_sessions


def admin_required(func):
    @wraps(func)
    def wrapper(message, *args, **kwargs):
        if not is_admin(message.chat.id):
            bot.send_message(message.chat.id, "این بخش مخصوص مدیر فروشگاه است.")
            return
        return func(message, *args, **kwargs)
    return wrapper


def get_user(telegram_id):
    conn = get_db_connection()
    if conn is None:
        return None
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, full_name FROM users WHERE telegram_id = %s AND is_active = TRUE",
                    (telegram_id,)
                )
                return cur.fetchone()
    finally:
        conn.close()


def customer_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("نمایش کالاها"),
        types.KeyboardButton("ثبت سفارش"),
        types.KeyboardButton("سفارش‌های من"),
        types.KeyboardButton("ورود مدیر")
    )
    return markup


def admin_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("نمایش کالاها"),
        types.KeyboardButton("افزودن کالا"),
        types.KeyboardButton("نمایش کاربران"),
        types.KeyboardButton("نمایش سفارش‌ها"),
        types.KeyboardButton("تغییر وضعیت سفارش"),
        types.KeyboardButton("خروج مدیر")
    )
    return markup


@bot.message_handler(commands=["start"])
def start(message):
    user = get_user(message.from_user.id)
    if user:
        bot.send_message(
            message.chat.id,
            f"سلام {user[1]}، به فروشگاه خوش آمدید.",
            reply_markup=customer_menu()
        )
        return

    msg = bot.send_message(
        message.chat.id,
        "به فروشگاه خوش آمدید.\nبرای ساخت حساب، نام و نام خانوادگی خود را وارد کنید:"
    )
    bot.register_next_step_handler(msg, register_user)


def register_user(message):
    full_name = (message.text or "").strip()
    if len(full_name) < 2:
        msg = bot.send_message(message.chat.id, "نام معتبر نیست. لطفاً دوباره نام کامل را وارد کنید:")
        bot.register_next_step_handler(msg, register_user)
        return

    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "اتصال به پایگاه داده برقرار نشد.")
        return

    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users (telegram_id, full_name)
                    VALUES (%s, %s)
                    ON CONFLICT (telegram_id)
                    DO UPDATE SET full_name = EXCLUDED.full_name, is_active = TRUE
                    RETURNING id
                    """,
                    (message.from_user.id, full_name)
                )
        bot.send_message(
            message.chat.id,
            "حساب شما با موفقیت ساخته شد.",
            reply_markup=customer_menu()
        )
    except Error as error:
        bot.send_message(message.chat.id, f"خطا در ثبت کاربر: {error}")
    finally:
        conn.close()


@bot.message_handler(func=lambda message: message.text == "ورود مدیر")
def admin_login_start(message):
    msg = bot.send_message(message.chat.id, "نام کاربری مدیر را وارد کنید:")
    bot.register_next_step_handler(msg, admin_login_username)


def admin_login_username(message):
    username = (message.text or "").strip()
    msg = bot.send_message(message.chat.id, "رمز عبور مدیر را وارد کنید:")
    bot.register_next_step_handler(msg, admin_login_password, username)


def admin_login_password(message, username):
    password = (message.text or "").strip()
    if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
        admin_sessions.add(message.chat.id)
        bot.send_message(message.chat.id, "ورود مدیر موفقیت‌آمیز بود.", reply_markup=admin_menu())
    else:
        bot.send_message(message.chat.id, "نام کاربری یا رمز عبور اشتباه است.", reply_markup=customer_menu())


@bot.message_handler(func=lambda message: message.text == "خروج مدیر")
@admin_required
def admin_logout(message):
    admin_sessions.discard(message.chat.id)
    bot.send_message(message.chat.id, "از حساب مدیر خارج شدید.", reply_markup=customer_menu())


@bot.message_handler(func=lambda message: message.text == "نمایش کالاها")
def show_products(message):
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "اتصال به پایگاه داده برقرار نشد.")
        return
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, name, description, price, stock
                FROM products
                WHERE is_active = TRUE
                ORDER BY id
                """
            )
            rows = cur.fetchall()

        if not rows:
            bot.send_message(message.chat.id, "هنوز کالایی ثبت نشده است.")
            return

        lines = ["فهرست کالاها:"]
        for product_id, name, description, price, stock in rows:
            lines.append(
                f"\nکد: {product_id}\nنام: {name}\nتوضیحات: {description or 'ندارد'}"
                f"\nقیمت: {price:,.0f}\nموجودی: {stock}\n" + "-" * 24
            )
        bot.send_message(message.chat.id, "\n".join(lines))
    except Error as error:
        bot.send_message(message.chat.id, f"خطا در دریافت کالاها: {error}")
    finally:
        conn.close()


@bot.message_handler(func=lambda message: message.text == "افزودن کالا")
@admin_required
def add_product_start(message):
    msg = bot.send_message(message.chat.id, "نام کالا را وارد کنید:")
    bot.register_next_step_handler(msg, add_product_name)


def add_product_name(message):
    name = (message.text or "").strip()
    if not name:
        msg = bot.send_message(message.chat.id, "نام کالا نمی‌تواند خالی باشد. دوباره وارد کنید:")
        bot.register_next_step_handler(msg, add_product_name)
        return
    msg = bot.send_message(message.chat.id, "توضیحات کالا را وارد کنید (برای بدون توضیحات، - بفرستید):")
    bot.register_next_step_handler(msg, add_product_description, name)


def add_product_description(message, name):
    description = (message.text or "").strip()
    description = None if description == "-" else description
    msg = bot.send_message(message.chat.id, "قیمت کالا را به عدد وارد کنید:")
    bot.register_next_step_handler(msg, add_product_price, name, description)


def add_product_price(message, name, description):
    try:
        price = float((message.text or "").replace(",", "").strip())
        if price < 0:
            raise ValueError
    except ValueError:
        msg = bot.send_message(message.chat.id, "قیمت معتبر نیست. یک عدد صفر یا بیشتر وارد کنید:")
        bot.register_next_step_handler(msg, add_product_price, name, description)
        return
    msg = bot.send_message(message.chat.id, "تعداد موجودی کالا را وارد کنید:")
    bot.register_next_step_handler(msg, add_product_stock, name, description, price)


def add_product_stock(message, name, description, price):
    try:
        stock = int((message.text or "").strip())
        if stock < 0:
            raise ValueError
    except ValueError:
        msg = bot.send_message(message.chat.id, "موجودی باید عدد صحیح صفر یا بیشتر باشد:")
        bot.register_next_step_handler(msg, add_product_stock, name, description, price)
        return

    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "اتصال به پایگاه داده برقرار نشد.")
        return
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO products (name, description, price, stock)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id
                    """,
                    (name, description, price, stock)
                )
                product_id = cur.fetchone()[0]
        bot.send_message(message.chat.id, f"کالا با موفقیت ثبت شد.\nکد کالا: {product_id}", reply_markup=admin_menu())
    except Error as error:
        bot.send_message(message.chat.id, f"خطا در ثبت کالا: {error}")
    finally:
        conn.close()


@bot.message_handler(func=lambda message: message.text == "ثبت سفارش")
def create_order_start(message):
    user = get_user(message.from_user.id)
    if not user:
        bot.send_message(message.chat.id, "ابتدا با دستور /start حساب خود را بسازید.")
        return
    msg = bot.send_message(message.chat.id, "کد کالای موردنظر را وارد کنید:")
    bot.register_next_step_handler(msg, create_order_product)


def create_order_product(message):
    try:
        product_id = int((message.text or "").strip())
        if product_id < 1:
            raise ValueError
    except ValueError:
        msg = bot.send_message(message.chat.id, "کد کالا باید عدد مثبت باشد. دوباره وارد کنید:")
        bot.register_next_step_handler(msg, create_order_product)
        return
    msg = bot.send_message(message.chat.id, "تعداد موردنظر را وارد کنید:")
    bot.register_next_step_handler(msg, create_order_quantity, product_id)


def create_order_quantity(message, product_id):
    try:
        quantity = int((message.text or "").strip())
        if quantity < 1:
            raise ValueError
    except ValueError:
        msg = bot.send_message(message.chat.id, "تعداد باید عدد صحیح مثبت باشد. دوباره وارد کنید:")
        bot.register_next_step_handler(msg, create_order_quantity, product_id)
        return

    user = get_user(message.from_user.id)
    if not user:
        bot.send_message(message.chat.id, "حساب کاربری پیدا نشد. دوباره /start را اجرا کنید.")
        return

    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "اتصال به پایگاه داده برقرار نشد.")
        return

    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT name, price, stock FROM products WHERE id = %s AND is_active = TRUE FOR UPDATE",
                    (product_id,)
                )
                product = cur.fetchone()
                if not product:
                    bot.send_message(message.chat.id, "کالایی با این کد پیدا نشد.")
                    return
                if product[2] < quantity:
                    bot.send_message(message.chat.id, f"موجودی کافی نیست. موجودی فعلی: {product[2]}")
                    return

                total = product[1] * quantity
                cur.execute(
                    "INSERT INTO orders (user_id, total_amount) VALUES (%s, %s) RETURNING id",
                    (user[0], total)
                )
                order_id = cur.fetchone()[0]
                cur.execute(
                    """
                    INSERT INTO order_items (order_id, product_id, quantity, unit_price)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (order_id, product_id, quantity, product[1])
                )
                cur.execute(
                    "UPDATE products SET stock = stock - %s WHERE id = %s",
                    (quantity, product_id)
                )
        bot.send_message(
            message.chat.id,
            f"سفارش شما ثبت شد.\nشماره سفارش: {order_id}\nکالا: {product[0]}"
            f"\nتعداد: {quantity}\nمبلغ کل: {total:,.0f}",
            reply_markup=customer_menu()
        )
    except Error as error:
        bot.send_message(message.chat.id, f"خطا در ثبت سفارش: {error}")
    finally:
        conn.close()


@bot.message_handler(func=lambda message: message.text == "سفارش‌های من")
def show_my_orders(message):
    user = get_user(message.from_user.id)
    if not user:
        bot.send_message(message.chat.id, "ابتدا با دستور /start حساب خود را بسازید.")
        return
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "اتصال به پایگاه داده برقرار نشد.")
        return
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT o.id, o.order_date, o.status, o.total_amount,
                       p.name, oi.quantity
                FROM orders o
                JOIN order_items oi ON oi.order_id = o.id
                JOIN products p ON p.id = oi.product_id
                WHERE o.user_id = %s
                ORDER BY o.order_date DESC, o.id DESC
                """,
                (user[0],)
            )
            rows = cur.fetchall()
        if not rows:
            bot.send_message(message.chat.id, "هنوز سفارشی ثبت نکرده‌اید.")
            return
        lines = ["سفارش‌های شما:"]
        for row in rows:
            lines.append(
                f"\nشماره سفارش: {row[0]}\nتاریخ: {row[1]:%Y-%m-%d %H:%M}"
                f"\nوضعیت: {row[2]}\nمبلغ: {row[3]:,.0f}"
                f"\nکالا: {row[4]}\nتعداد: {row[5]}\n" + "-" * 24
            )
        bot.send_message(message.chat.id, "\n".join(lines))
    except Error as error:
        bot.send_message(message.chat.id, f"خطا در دریافت سفارش‌ها: {error}")
    finally:
        conn.close()


@bot.message_handler(func=lambda message: message.text == "نمایش کاربران")
@admin_required
def show_users(message):
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "اتصال به پایگاه داده برقرار نشد.")
        return
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, full_name, phone, email FROM users WHERE is_active = TRUE ORDER BY id")
            rows = cur.fetchall()
        if not rows:
            bot.send_message(message.chat.id, "کاربری ثبت نشده است.")
            return
        lines = ["کاربران فروشگاه:"]
        for row in rows:
            lines.append(
                f"\nشناسه: {row[0]}\nنام: {row[1]}\nتلفن: {row[2] or 'ثبت نشده'}"
                f"\nایمیل: {row[3] or 'ثبت نشده'}\n" + "-" * 24
            )
        bot.send_message(message.chat.id, "\n".join(lines))
    except Error as error:
        bot.send_message(message.chat.id, f"خطا در دریافت کاربران: {error}")
    finally:
        conn.close()


@bot.message_handler(func=lambda message: message.text == "نمایش سفارش‌ها")
@admin_required
def show_all_orders(message):
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "اتصال به پایگاه داده برقرار نشد.")
        return
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT o.id, u.full_name, o.order_date, o.status, o.total_amount,
                       p.name, oi.quantity
                FROM orders o
                JOIN users u ON u.id = o.user_id
                JOIN order_items oi ON oi.order_id = o.id
                JOIN products p ON p.id = oi.product_id
                ORDER BY o.order_date DESC, o.id DESC
                """
            )
            rows = cur.fetchall()
        if not rows:
            bot.send_message(message.chat.id, "سفارشی ثبت نشده است.")
            return
        lines = ["همه سفارش‌ها:"]
        for row in rows:
            lines.append(
                f"\nشماره سفارش: {row[0]}\nکاربر: {row[1]}\nتاریخ: {row[2]:%Y-%m-%d %H:%M}"
                f"\nوضعیت: {row[3]}\nمبلغ: {row[4]:,.0f}\nکالا: {row[5]}"
                f"\nتعداد: {row[6]}\n" + "-" * 24
            )
        bot.send_message(message.chat.id, "\n".join(lines))
    except Error as error:
        bot.send_message(message.chat.id, f"خطا در دریافت سفارش‌ها: {error}")
    finally:
        conn.close()


@bot.message_handler(func=lambda message: message.text == "تغییر وضعیت سفارش")
@admin_required
def update_order_start(message):
    msg = bot.send_message(
        message.chat.id,
        "شناسه سفارش و وضعیت جدید را با | جدا کنید.\n"
        "وضعیت‌های مجاز: ثبت شده، در حال پردازش، ارسال شده، تحویل شده، لغو شده\n"
        "نمونه: 12|ارسال شده"
    )
    bot.register_next_step_handler(msg, update_order_status)


def update_order_status(message):
    parts = (message.text or "").split("|", 1)
    allowed = {"ثبت شده", "در حال پردازش", "ارسال شده", "تحویل شده", "لغو شده"}
    if len(parts) != 2 or not parts[0].strip().isdigit() or parts[1].strip() not in allowed:
        bot.send_message(message.chat.id, "فرمت یا وضعیت واردشده معتبر نیست.", reply_markup=admin_menu())
        return

    order_id = int(parts[0].strip())
    status = parts[1].strip()
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "اتصال به پایگاه داده برقرار نشد.")
        return
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE orders SET status = %s WHERE id = %s RETURNING id",
                    (status, order_id)
                )
                updated = cur.fetchone()
        if updated:
            bot.send_message(message.chat.id, "وضعیت سفارش به‌روزرسانی شد.", reply_markup=admin_menu())
        else:
            bot.send_message(message.chat.id, "سفارشی با این شناسه پیدا نشد.", reply_markup=admin_menu())
    except Error as error:
        bot.send_message(message.chat.id, f"خطا در تغییر وضعیت: {error}")
    finally:
        conn.close()


@bot.message_handler(commands=["menu"])
def menu(message):
    if is_admin(message.chat.id):
        bot.send_message(message.chat.id, "منوی مدیریت:", reply_markup=admin_menu())
    elif get_user(message.from_user.id):
        bot.send_message(message.chat.id, "منوی فروشگاه:", reply_markup=customer_menu())
    else:
        start(message)


@bot.message_handler(func=lambda message: True)
def unknown_message(message):
    bot.send_message(message.chat.id, "از گزینه‌های منو استفاده کنید یا دستور /start را بفرستید.")


if __name__ == "__main__":
    create_tables()
    print("Store bot is running...")
    bot.infinity_polling(skip_pending=True)
