import json
import os
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

load_dotenv()

ASK_NAME, ASK_CONTACT, ASK_PROJECT = range(3)
DATA_FILE = Path("leads.json")

FAQ_ITEMS = {
    "faq_price": {
        "button": "Pricing & Packages",
        "answer": (
            "<b>Pricing & Packages</b>\n\n"
            "• <b>FAQ / Info Bot:</b> $20 – $35 (1–2 days)\n"
            "• <b>Booking / Lead Bot:</b> $30 – $50 (2–3 days)\n"
            "• <b>Custom API / Payment Bot:</b> from $60\n\n"
            "Want a quick quote for your exact idea?"
        ),
    },
    "faq_time": {
        "button": "Delivery Timeline",
        "answer": (
            "<b>Delivery Timeline</b>\n\n"
            "Most MVP Telegram bots are delivered within <b>2 to 5 business days</b>, "
            "including cloud deployment (Render / VPS) and full documentation."
        ),
    },
    "faq_stack": {
        "button": "Tech Stack & Hosting",
        "answer": (
            "<b>Tech Stack & Hosting</b>\n\n"
            "• Python 3.12 + <code>python-telegram-bot</code> (async)\n"
            "• Webhooks, REST APIs, Google Sheets / PostgreSQL / JSON\n"
            "• Deployed on Render, Railway, or Linux VPS with HTTPS"
        ),
    },
    "faq_support": {
        "button": "Revisions & Support",
        "answer": (
            "<b>Revisions & Support</b>\n\n"
            "Every project includes <b>2 free revision rounds</b> and "
            "<b>14 days of post-launch bug-fix support</b>."
        ),
    },
}


def main_menu_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(item["button"], callback_data=key)]
        for key, item in FAQ_ITEMS.items()
    ]
    rows.append([InlineKeyboardButton("Request a Custom Quote", callback_data="start_lead")])
    return InlineKeyboardMarkup(rows)


def after_faq_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Request a Custom Quote", callback_data="start_lead")],
        [InlineKeyboardButton("Back to FAQ Menu", callback_data="back_menu")],
    ])


def save_lead(entry: dict) -> None:
    leads = []
    if DATA_FILE.exists():
        try:
            leads = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            leads = []
    leads.append(entry)
    DATA_FILE.write_text(json.dumps(leads, indent=2, ensure_ascii=False), encoding="utf-8")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Hello! Welcome to our <b>FAQ & Project Inquiry Assistant</b>.\n\n"
        "Select a topic below for instant answers, or request a custom quote:",
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(),
    )


async def handle_faq_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    if query.data == "back_menu":
        await query.edit_message_text(
            "Select a topic below or request a custom quote:",
            reply_markup=main_menu_keyboard(),
        )
        return

    faq = FAQ_ITEMS.get(query.data)
    if faq:
        await query.edit_message_text(
            faq["answer"],
            parse_mode="HTML",
            reply_markup=after_faq_keyboard(),
        )


async def start_lead(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "<b>Custom Quote Request (Step 1/3)</b>\n\nWhat is your name?",
        parse_mode="HTML",
    )
    return ASK_NAME


async def ask_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    name = (update.message.text or "").strip()
    if len(name) < 2:
        await update.message.reply_text("Please enter a valid name (at least 2 characters).")
        return ASK_NAME

    context.user_data["name"] = name
    await update.message.reply_text(
        "<b>Step 2/3:</b> Share your best contact (Email, @username, or WhatsApp/Phone):",
        parse_mode="HTML",
    )
    return ASK_CONTACT


async def ask_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    contact = (update.message.text or "").strip()
    if len(contact) < 4:
        await update.message.reply_text("Please enter a valid email, phone number, or @username.")
        return ASK_CONTACT

    context.user_data["contact"] = contact
    await update.message.reply_text(
        "<b>Step 3/3:</b> Briefly describe your project or question:",
        parse_mode="HTML",
    )
    return ASK_PROJECT


async def ask_project(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    details = (update.message.text or "").strip()
    if len(details) < 5:
        await update.message.reply_text("Please add a bit more detail (at least 5 characters).")
        return ASK_PROJECT

    user = update.effective_user
    lead = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "tg_user_id": user.id if user else None,
        "tg_username": f"@{user.username}" if user and user.username else None,
        "name": context.user_data.get("name"),
        "contact": context.user_data.get("contact"),
        "project": details,
    }
    save_lead(lead)

    admin_chat_id = os.getenv("ADMIN_CHAT_ID")
    if admin_chat_id:
        admin_msg = (
            "<b>New FAQ Lead Captured</b>\n"
            f"Name: {lead['name']}\n"
            f"Contact: {lead['contact']}\n"
            f"Telegram: {lead['tg_username'] or lead['tg_user_id']}\n"
            f"Project: {lead['project']}"
        )
        try:
            await context.bot.send_message(
                chat_id=int(admin_chat_id),
                text=admin_msg,
                parse_mode="HTML",
            )
        except Exception as exc:
            print(f"Admin notify error: {exc}")

    context.user_data.clear()
    await update.message.reply_text(
        "Thank you! Your inquiry has been received. We will review it and reply shortly.",
        reply_markup=main_menu_keyboard(),
    )
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text(
        "Request cancelled. Choose a topic below anytime:",
        reply_markup=main_menu_keyboard(),
    )
    return ConversationHandler.END


async def keyword_auto_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (update.message.text or "").lower()
    if any(word in text for word in ("price", "cost", "rate", "how much", "quote")):
        faq = FAQ_ITEMS["faq_price"]
        await update.message.reply_text(faq["answer"], parse_mode="HTML", reply_markup=after_faq_keyboard())
    elif any(word in text for word in ("time", "long", "deadline", "days", "fast")):
        faq = FAQ_ITEMS["faq_time"]
        await update.message.reply_text(faq["answer"], parse_mode="HTML", reply_markup=after_faq_keyboard())
    elif any(word in text for word in ("tech", "python", "host", "server", "database")):
        faq = FAQ_ITEMS["faq_stack"]
        await update.message.reply_text(faq["answer"], parse_mode="HTML", reply_markup=after_faq_keyboard())
    else:
        await update.message.reply_text(
            "Here are our quick answers — or tap <b>Request a Custom Quote</b> to leave your details:",
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(),
        )


def main() -> None:
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN is not set.")

    app = Application.builder().token(token).build()

    lead_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(start_lead, pattern="^start_lead$")],
        states={
            ASK_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_name)],
            ASK_CONTACT: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_contact)],
            ASK_PROJECT: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_project)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(lead_conv)
    app.add_handler(CallbackQueryHandler(handle_faq_buttons, pattern="^(faq_|back_menu)"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, keyword_auto_reply))

    webhook_url = (os.getenv("WEBHOOK_URL") or "").strip()
    if webhook_url:
        host = os.getenv("HOST", "0.0.0.0")
        port = int(os.getenv("PORT", "8080"))
        secret = os.getenv("WEBHOOK_SECRET", "FaqLeadSec9482xP")
        print(f"Running in webhook mode on {host}:{port} -> {webhook_url}")
        app.run_webhook(
            listen=host,
            port=port,
            url_path="webhook",
            webhook_url=webhook_url,
            secret_token=secret,
        )
    else:
        print("Running in local polling mode...")
        app.run_polling()


if __name__ == "__main__":
    main()
