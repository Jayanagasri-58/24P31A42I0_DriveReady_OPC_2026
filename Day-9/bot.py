"""Sweet Crumbs on Telegram: the new front door (replaces app.py). team.py is unchanged from Day 8."""
import asyncio, logging, os, uuid
from dotenv import load_dotenv
load_dotenv()

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (Application, CommandHandler, MessageHandler,
                          CallbackQueryHandler, ContextTypes, filters)
from langgraph.types import Command
from langgraph.errors import GraphRecursionError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                    handlers=[logging.FileHandler("team.log", encoding="utf-8"), logging.StreamHandler()])
logging.getLogger("httpx").setLevel(logging.WARNING)       # httpx logs URLs that contain the bot token
logging.getLogger("httpcore").setLevel(logging.WARNING)

from team import graph                                      # tools.py loads .env too
from tools import MENU
from bot_logic import build_payload, order_summary, parse_button, menu_text

log = logging.getLogger("team")
try:
    OWNER_CHAT_ID = int(os.environ["OWNER_CHAT_ID"])
except (KeyError, ValueError):
    raise SystemExit("OWNER_CHAT_ID is missing or not a number in .env. Put 0 for now, run the bot, "
                     "send /myid from the owner's phone, then put the real number in .env.")

pending = {}                                                # thread_id -> customer chat id (lost on restart)
SORRY_SLOW = "Sorry, that took longer than expected. The owner will reply personally."
SORRY_ERR = "Sorry, something went wrong. Please try again in a minute."


def run_team(payload, tid):
    config = {"configurable": {"thread_id": tid}, "recursion_limit": 15}
    return graph.invoke(payload, config)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("Hi! I'm the Sweet Crumbs helper. Ask about cakes, or place an order. /menu shows prices.")


async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(f"Your chat id is {update.effective_chat.id}")


async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(menu_text(MENU))              # no model call needed


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or not update.message.text:        # edited messages, etc.
        return
    chat_id = update.effective_chat.id
    payload = build_payload(chat_id, OWNER_CHAT_ID, update.message.text)
    if payload is None:
        await update.message.reply_text("Please type your question or order.")
        return
    tid = str(uuid.uuid4())
    log.info("telegram: new request from %s", payload["role"])
    try:
        result = await asyncio.to_thread(run_team, payload, tid)  # slow code runs in a helper thread
    except GraphRecursionError:
        await update.message.reply_text(SORRY_SLOW)
        return
    except Exception:
        log.exception("team error")
        await update.message.reply_text(SORRY_ERR)
        return
    reply = result.get("reply", "Thanks! We'll get back to you.")
    if "__interrupt__" in result:                                 # an order is waiting for the owner
        o = result["__interrupt__"][0].value["order"]
        pending[tid] = chat_id
        buttons = InlineKeyboardMarkup([[InlineKeyboardButton("Approve", callback_data=f"yes|{tid}"),
                                         InlineKeyboardButton("Decline", callback_data=f"no|{tid}")]])
        try:
            await context.bot.send_message(OWNER_CHAT_ID, order_summary(o), reply_markup=buttons)
        except Exception:                                         # e.g. the owner never pressed Start on the bot
            log.exception("could not reach the owner")
            pending.pop(tid, None)
            reply = "Thanks! The owner will confirm your order personally."
    await update.message.reply_text(reply)


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()                                          # always answer a button press
    if query.from_user.id != OWNER_CHAT_ID:                       # only the owner can approve
        return
    parsed = parse_button(query.data)
    if parsed is None:
        return
    answer, tid = parsed
    customer = pending.pop(tid, None)
    if customer is None:
        await query.edit_message_text("Already handled.")
        return
    try:
        result = await asyncio.to_thread(run_team, Command(resume=answer), tid)
    except Exception:
        log.exception("resume failed for %s", tid)
        await context.bot.send_message(OWNER_CHAT_ID, "Something went wrong with that order. Please contact the customer yourself.")
        await context.bot.send_message(customer, "Sorry, we couldn't confirm your order. The owner will contact you shortly.")
        return
    await query.edit_message_text(query.message.text + ("\nApproved" if answer == "yes" else "\nDeclined"))
    await context.bot.send_message(customer, result.get("reply", "Your order has been handled."))


def main() -> None:
    app = Application.builder().token(os.environ["TELEGRAM_BOT_TOKEN"]).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("myid", myid))
    app.add_handler(CommandHandler("menu", menu))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.UpdateType.MESSAGE, on_message))
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
