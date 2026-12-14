import os
import logging
import asyncio
import json
from typing import Any

import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, ContextTypes,
    MessageHandler, filters
)

import os

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8242493662:AAEuhjLSkdjjl-S10IU1XU77TBouaMPdOX0")
MOSSMOON_API_KEY = os.getenv("MOSSMOON_API_KEY", "mm_live_55e7f649e406312d112f068253f70851")
MOSSMOON_LINE_ID = os.getenv("MOSSMOON_LINE_ID", "")
OWNER_ID = os.getenv("OWNER_ID", "8481658827")
API_BASE = "https://mossmoon.app/api/v1"

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO
)
log = logging.getLogger("scorpion-mossmoon")


def owner_only(update: Update) -> bool:
    if not OWNER_ID:
        return True
    user = update.effective_user
    return bool(user and str(user.id) == OWNER_ID)


def api_request(method: str, path: str, payload=None, authenticated=True) -> Any:
    headers = {"Accept": "application/json"}
    if authenticated:
        if not MOSSMOON_API_KEY:
            raise RuntimeError("لم يتم ضبط مفتاح Mossmoon في إعدادات الاستضافة")
        headers["Authorization"] = f"Bearer {MOSSMOON_API_KEY}"
    response = requests.request(
        method, API_BASE + path, headers=headers, json=payload, timeout=30
    )
    try:
        data = response.json()
    except ValueError:
        data = {"message": response.text[:500]}
    if not response.ok:
        msg = data.get("message") or data.get("error") or f"HTTP {response.status_code}"
        raise RuntimeError(str(msg))
    return data


def format_data(value: Any, limit: int = 3200) -> str:
    result = json.dumps(value, ensure_ascii=False, indent=2)
    if len(result) > limit:
        result = result[:limit] + "\n… تم اختصار النتيجة"
    return result


async def deny(update: Update) -> None:
    if update.effective_message:
        await update.effective_message.reply_text("هذا البوت مخصص للمالك فقط")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not owner_only(update):
        return await deny(update)
    keyboard = [
        [InlineKeyboardButton("📦 خدمات Mossmoon", callback_data="services")],
        [InlineKeyboardButton("💰 رصيد الحساب", callback_data="balance")],
        [InlineKeyboardButton("📱 خطوط واتساب", callback_data="lines")],
        [InlineKeyboardButton("🔎 البحث عن Username", callback_data="lookup")],
        [InlineKeyboardButton("🧾 استخدام Enrichment", callback_data="enrichment")],
        [InlineKeyboardButton("ℹ️ المساعدة", callback_data="help")],
    ]
    await update.effective_message.reply_text(
        "🦂 SCORPION API BOT\n\nاختر الخدمة:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not owner_only(update):
        return await deny(update)
    await update.effective_message.reply_text(
        "الأوامر:\n/start - القائمة الرئيسية\n/services - الخدمات\n"
        "/balance - الرصيد\n/lines - خطوط واتساب\n"
        "/enrichment - خطة واستهلاك Enrichment\n"
        "/lookup @username [PIN] - البحث عن اسم مستخدم\n\n"
        "يمكنك أيضًا الضغط على زر البحث ثم إرسال اسم المستخدم، "
        "وإذا طلب واتساب PIN أرسله في رسالة تالية.\n"
        "تظهر phone_e164 فقط إذا كان واتساب يتيح الرقم. قد تكون null.\n"
        "لا يمكن تحويل WhatsApp ID أو LID إلى رقم هاتف بالتخمين."
    )


async def services_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not owner_only(update):
        return await deny(update)
    try:
        data = await asyncio.to_thread(api_request, "GET", "/services", None, False)
        await update.effective_message.reply_text("📦 خدمات Mossmoon\n\n" + format_data(data))
    except Exception as exc:
        await update.effective_message.reply_text("تعذر جلب الخدمات:\n" + str(exc)[:700])


async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not owner_only(update):
        return await deny(update)
    try:
        data = await asyncio.to_thread(api_request, "GET", "/balance")
        await update.effective_message.reply_text("💰 الرصيد\n\n" + format_data(data, 1500))
    except Exception as exc:
        await update.effective_message.reply_text("تعذر جلب الرصيد:\n" + str(exc)[:700])


async def lines_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not owner_only(update):
        return await deny(update)
    try:
        data = await asyncio.to_thread(api_request, "GET", "/wa/lines")
        await update.effective_message.reply_text("📱 خطوط واتساب\n\n" + format_data(data))
    except Exception as exc:
        await update.effective_message.reply_text("تعذر جلب الخطوط:\n" + str(exc)[:700])


async def enrichment_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not owner_only(update):
        return await deny(update)
    try:
        data = await asyncio.to_thread(api_request, "GET", "/enrichment")
        await update.effective_message.reply_text("🧾 Enrichment\n\n" + format_data(data, 2500))
    except Exception as exc:
        await update.effective_message.reply_text("تعذر جلب البيانات:\n" + str(exc)[:700])


async def lookup_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not owner_only(update):
        return await deny(update)
    if not MOSSMOON_LINE_ID:
        await update.effective_message.reply_text(
            "لم يتم ضبط MOSSMOON_LINE_ID في إعدادات الاستضافة. "
            "أضف معرّف خط واتساب من لوحة Mossmoon أولاً."
        )
        return
    context.user_data["awaiting_username"] = True
    context.user_data.pop("awaiting_pin", None)
    await update.effective_message.reply_text(
        "أرسل اسم المستخدم الذي تريد البحث عنه مثل @username\n"
        "إذا لم يكن لديه PIN، أرسل الاسم فقط."
    )


async def lookup_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not owner_only(update):
        return await deny(update)
    if not MOSSMOON_LINE_ID:
        await update.effective_message.reply_text("أضف MOSSMOON_LINE_ID في إعدادات الاستضافة أولاً.")
        return
    if not context.args:
        return await lookup_start(update, context)
    username = context.args[0].strip()
    pin = context.args[1].strip() if len(context.args) > 1 else None
    await do_lookup(update.effective_message, username, pin)


async def do_lookup(message, username: str, pin: str | None) -> None:
    username = username.strip()
    if not username or len(username) > 128:
        await message.reply_text("اسم المستخدم غير صحيح.")
        return
    if not username.startswith("@"):
        username = "@" + username
    payload = {"username": username}
    if pin:
        payload["username_pin"] = pin
    path = f"/wa/lines/{MOSSMOON_LINE_ID}/usernames/lookup"
    await message.reply_text("⏳ جارٍ البحث عبر Mossmoon…")
    try:
        data = await asyncio.to_thread(api_request, "POST", path, payload)
        result = data.get("data", data) if isinstance(data, dict) else data
        phone = result.get("phone_e164") if isinstance(result, dict) else None
        wa_id = result.get("wa_id") if isinstance(result, dict) else None
        rows = [
            "🔎 نتيجة البحث",
            f"Username: {result.get('username', username) if isinstance(result, dict) else username}",
            f"Phone: {phone if phone else 'غير متاح / مخفي من واتساب'}",
            f"WhatsApp ID: {wa_id or 'غير متاح'}",
        ]
        if isinstance(result, dict):
            if result.get("is_business") is not None:
                rows.append(f"Business: {result.get('is_business')}")
            if result.get("business_name"):
                rows.append(f"Business name: {result.get('business_name')}")
            if result.get("is_me") is not None:
                rows.append(f"Is me: {result.get('is_me')}")
            if result.get("source"):
                rows.append(f"Source: {result.get('source')}")
        await message.reply_text("\n".join(rows) + "\n\n" +
            ("ملاحظة: واتساب لم يكشف رقم الهاتف." if not phone else "تم إرجاع الرقم من واجهة Mossmoon."))
    except Exception as exc:
        await message.reply_text("فشل البحث:\n" + str(exc)[:900])


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not owner_only(update):
        return await deny(update)
    text = (update.effective_message.text or "").strip()
    if context.user_data.get("awaiting_username"):
        parts = text.split()
        username = parts[0]
        pin = parts[1] if len(parts) > 1 else None
        context.user_data.pop("awaiting_username", None)
        if pin:
            await do_lookup(update.effective_message, username, pin)
        else:
            context.user_data["pending_username"] = username
            context.user_data["awaiting_pin"] = True
            await update.effective_message.reply_text(
                "هل يتطلب اسم المستخدم PIN؟\n"
                "إذا نعم أرسل PIN الآن\n"
                "إذا لا أرسل: تخطي"
            )
        return
    if context.user_data.get("awaiting_pin"):
        username = context.user_data.pop("pending_username", "")
        context.user_data.pop("awaiting_pin", None)
        pin = None if text.lower() in ("تخطي", "skip", "لا", "no") else text
        await do_lookup(update.effective_message, username, pin)
        return


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if not owner_only(update):
        await query.edit_message_text("هذا البوت مخصص للمالك فقط")
        return
    if query.data == "lookup":
        await lookup_start(update, context)
    elif query.data == "services":
        await services_cmd(update, context)
    elif query.data == "balance":
        await balance_cmd(update, context)
    elif query.data == "lines":
        await lines_cmd(update, context)
    elif query.data == "enrichment":
        await enrichment_cmd(update, context)
    elif query.data == "help":
        await help_cmd(update, context)


def main() -> None:
    missing = []
    if not TELEGRAM_BOT_TOKEN:
        missing.append("TELEGRAM_BOT_TOKEN")
    if not MOSSMOON_API_KEY:
        missing.append("MOSSMOON_API_KEY")
    if not MOSSMOON_LINE_ID:
        missing.append("MOSSMOON_LINE_ID")
    if missing:
        raise SystemExit("أضف المتغيرات التالية في إعدادات الاستضافة: " + ", ".join(missing))
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("services", services_cmd))
    app.add_handler(CommandHandler("balance", balance_cmd))
    app.add_handler(CommandHandler("lines", lines_cmd))
    app.add_handler(CommandHandler("enrichment", enrichment_cmd))
    app.add_handler(CommandHandler("lookup", lookup_command))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    log.info("SCORPION Mossmoon bot started")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
