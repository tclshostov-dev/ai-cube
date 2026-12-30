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


from app.telegram_bot import internal_api_headers


def test_internal_api_headers_use_bearer_token(monkeypatch):
    monkeypatch.setenv("KHETRA_API_TOKEN", "test-secret")
    assert internal_api_headers() == {"Authorization": "Bearer test-secret"}


def test_internal_api_headers_fail_closed_without_token(monkeypatch):
    monkeypatch.delenv("KHETRA_API_TOKEN", raising=False)
    import pytest
    with pytest.raises(RuntimeError, match="KHETRA_API_TOKEN is not configured"):
        internal_api_headers()
