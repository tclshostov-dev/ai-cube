"""Telegram polling adapter for Beauty Compass.

Required environment:
- TELEGRAM_BOT_TOKEN: token from BotFather
- KHETRA_API_URL: base URL of the KHETRA API, e.g. https://example.com
- KHETRA_API_TOKEN: required shared secret; must match the API server setting
"""

import logging
import os

import httpx
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def internal_api_headers() -> dict[str, str]:
    """Build authenticated headers; never send private API requests anonymously."""
    api_token = os.getenv("KHETRA_API_TOKEN")
    if not api_token:
        raise RuntimeError("KHETRA_API_TOKEN is not configured")
    return {"Authorization": f"Bearer {api_token}"}


def split_telegram_message(message: str, limit: int = 4096) -> list[str]:
    """Split long text into Telegram-safe chunks without dropping content."""
    if limit < 1:
        raise ValueError("limit must be positive")

    chunks = []
    remaining = message or " "
    while len(remaining) > limit:
        split_at = remaining.rfind("\n", 0, limit + 1)
        if split_at <= 0:
            split_at = limit
        chunks.append(remaining[:split_at])
        remaining = remaining[split_at:].lstrip("\n")
    if remaining:
        chunks.append(remaining)
    return chunks


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(
            "Здравствуйте! Я Beauty Compass. Сейчас доступен текстовый режим: "
            "напишите вопрос или вставьте состав косметического средства. "
            "Отправка и анализ фотографий пока не подключены."
        )


async def handle_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not update.message or not update.message.text:
        return

    api_url = os.getenv("KHETRA_API_URL", "").rstrip("/")
    if not api_url:
        await update.message.reply_text(
            "Сервис пока не настроен. Попробуйте позже."
        )
        logger.error("KHETRA_API_URL is not configured")
        return

    try:
        headers = internal_api_headers()
    except RuntimeError:
        logger.error("KHETRA_API_TOKEN is not configured")
        await update.message.reply_text("Сервис пока не настроен. Попробуйте позже.")
        return

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{api_url}/api/chat",
                json={"message": update.message.text},
                headers=headers,
            )
            response.raise_for_status()
            reply = response.json()["reply"]
    except (httpx.HTTPError, KeyError, ValueError):
        logger.exception("Could not process Telegram message through KHETRA")
        await update.message.reply_text(
            "Не удалось получить ответ. Попробуйте немного позже."
        )
        return

    for chunk in split_telegram_message(str(reply)):
        await update.message.reply_text(chunk)


def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")

    application = Application.builder().token(token).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
    )
    application.run_polling()


if __name__ == "__main__":
    main()
