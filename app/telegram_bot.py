"""Telegram polling adapter for Beauty Compass.

Required environment:
- TELEGRAM_BOT_TOKEN: token from BotFather
- KHETRA_API_URL: base URL of the KHETRA API, e.g. https://example.com
- KHETRA_API_TOKEN: required shared secret; must match the API server setting
- TELEGRAM_ALLOWED_USER_IDS: comma-separated numeric Telegram user IDs; empty means deny all

The in-memory rate limiter is suitable only for the current single-process MVP.
Use a shared store before running multiple bot workers.
"""

import logging
import os
import time
from collections import deque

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

RATE_LIMIT_MAX_REQUESTS = 5
RATE_LIMIT_WINDOW_SECONDS = 60.0
_recent_requests: dict[int, deque[float]] = {}


def internal_api_headers() -> dict[str, str]:
    """Build authenticated headers; never send private API requests anonymously."""
    api_token = os.getenv("KHETRA_API_TOKEN")
    if not api_token:
        raise RuntimeError("KHETRA_API_TOKEN is not configured")
    return {"Authorization": f"Bearer {api_token}"}


def parse_allowed_user_ids(raw_value: str | None) -> set[int]:
    """Parse the Telegram allowlist. An unset or invalid value fails closed."""
    if not raw_value or not raw_value.strip():
        return set()

    try:
        user_ids = {int(value.strip()) for value in raw_value.split(",")}
    except ValueError:
        logger.error("TELEGRAM_ALLOWED_USER_IDS contains a non-numeric value")
        return set()

    if not user_ids or any(user_id <= 0 for user_id in user_ids):
        logger.error("TELEGRAM_ALLOWED_USER_IDS must contain positive numeric IDs")
        return set()
    return user_ids


def is_allowed_telegram_user(user_id: int | None, allowed_ids: set[int]) -> bool:
    return user_id is not None and user_id in allowed_ids


def check_rate_limit(user_id: int, now: float | None = None) -> bool:
    """Allow at most five requests per user in a rolling 60-second window."""
    current_time = time.monotonic() if now is None else now
    timestamps = _recent_requests.setdefault(user_id, deque())

    while timestamps and current_time - timestamps[0] >= RATE_LIMIT_WINDOW_SECONDS:
        timestamps.popleft()

    if len(timestamps) >= RATE_LIMIT_MAX_REQUESTS:
        return False

    timestamps.append(current_time)
    return True


def _authorized_user_id(update: Update) -> int | None:
    user = update.effective_user
    user_id = user.id if user else None
    allowed_ids = parse_allowed_user_ids(os.getenv("TELEGRAM_ALLOWED_USER_IDS"))
    if not is_allowed_telegram_user(user_id, allowed_ids):
        logger.warning("Rejected Telegram request from a user outside the allowlist")
        return None
    return user_id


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
    if not update.message:
        return
    if _authorized_user_id(update) is None:
        await update.message.reply_text("Доступ к боту не разрешён.")
        return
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

    user_id = _authorized_user_id(update)
    if user_id is None:
        await update.message.reply_text("Доступ к боту не разрешён.")
        return

    if not check_rate_limit(user_id):
        await update.message.reply_text(
            "Слишком много запросов. Подождите минуту и попробуйте снова."
        )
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
