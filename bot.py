"""Telegram front end. Customers chat with the assistant; leads and hand-offs go to the admin chat."""
from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from assistant import SupportAssistant, format_handoff, llm_from_env
from conversation import ConversationStore
from kb import KnowledgeBase

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bot")

COMPANY = os.getenv("COMPANY_NAME", "BrightSmile Dental")
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID")  # where hand-offs are sent

assistant = SupportAssistant(
    KnowledgeBase.from_folder(os.getenv("KNOWLEDGE_DIR", "knowledge")), llm_from_env(), COMPANY
)
memory = ConversationStore()


async def start(update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
    memory.clear(update.effective_chat.id)
    await update.message.reply_text(f"Hi! I'm the {COMPANY} assistant. Ask me about services, prices or booking.")


async def myid(update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
    """Helper for setup: put this number into ADMIN_CHAT_ID to receive hand-offs."""
    await update.message.reply_text(f"Your chat ID: {update.effective_chat.id}")


async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = update.message.text
    user = update.effective_user
    chat_id = update.effective_chat.id
    reply = assistant.reply(text, memory.history(chat_id))
    await update.message.reply_text(reply.answer)
    memory.add(chat_id, "customer", text)
    memory.add(chat_id, "assistant", reply.answer)
    log.info("user=%s intent=%s handoff=%s lead=%s", user.id, reply.intent, reply.handoff, sorted(reply.lead))

    if reply.handoff:
        if ADMIN_CHAT_ID:
            who = f"@{user.username}" if user.username else f"{user.full_name} (id {user.id})"
            await context.bot.send_message(chat_id=ADMIN_CHAT_ID, text=format_handoff(reply, who, text))
        if reply.intent == "booking":
            memory.clear(chat_id)  # lead delivered; next message starts a fresh conversation


def main() -> None:
    app = Application.builder().token(os.environ["TELEGRAM_BOT_TOKEN"]).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("myid", myid))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    log.info("Bot started for %s", COMPANY)
    app.run_polling()


if __name__ == "__main__":
    main()
