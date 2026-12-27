from app.telegram_bot import split_telegram_message


def test_split_telegram_message_keeps_short_message():
    assert split_telegram_message("Hello") == ["Hello"]


def test_split_telegram_message_splits_long_message_without_loss():
    message = "A" * 5000

    chunks = split_telegram_message(message, limit=4096)

    assert len(chunks) == 2
    assert all(len(chunk) <= 4096 for chunk in chunks)
    assert "".join(chunks) == message


def test_split_telegram_message_prefers_newline():
    message = "first\nsecond"

    assert split_telegram_message(message, limit=7) == ["first", "second"]
