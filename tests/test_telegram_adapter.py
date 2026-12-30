from types import SimpleNamespace

import pytest

from app.telegram_bot import (
    _recent_requests,
    check_rate_limit,
    internal_api_headers,
    is_allowed_telegram_user,
    parse_allowed_user_ids,
    split_telegram_message,
)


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


def test_internal_api_headers_use_bearer_token(monkeypatch):
    monkeypatch.setenv("KHETRA_API_TOKEN", "test-secret")
    assert internal_api_headers() == {"Authorization": "Bearer test-secret"}


def test_internal_api_headers_fail_closed_without_token(monkeypatch):
    monkeypatch.delenv("KHETRA_API_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="KHETRA_API_TOKEN is not configured"):
        internal_api_headers()


def test_allowlist_parses_numeric_ids():
    assert parse_allowed_user_ids("123, 456") == {123, 456}


def test_allowlist_denies_when_empty_or_unset():
    assert parse_allowed_user_ids(None) == set()
    assert parse_allowed_user_ids("  ") == set()


def test_allowlist_fails_closed_on_invalid_values():
    assert parse_allowed_user_ids("123,not-a-number") == set()
    assert parse_allowed_user_ids("-1") == set()


def test_user_must_be_in_allowlist():
    assert is_allowed_telegram_user(123, {123, 456})
    assert not is_allowed_telegram_user(789, {123, 456})
    assert not is_allowed_telegram_user(None, {123})


def test_rate_limit_allows_five_requests_then_blocks():
    user_id = 987654
    _recent_requests.pop(user_id, None)

    assert all(check_rate_limit(user_id, now=10.0 + i) for i in range(5))
    assert not check_rate_limit(user_id, now=15.0)


def test_rate_limit_resets_after_window():
    user_id = 987655
    _recent_requests.pop(user_id, None)

    assert all(check_rate_limit(user_id, now=20.0 + i) for i in range(5))
    assert not check_rate_limit(user_id, now=25.0)
    assert check_rate_limit(user_id, now=80.0)


def test_rate_limit_is_per_user():
    user_a = 987656
    user_b = 987657
    _recent_requests.pop(user_a, None)
    _recent_requests.pop(user_b, None)

    assert all(check_rate_limit(user_a, now=30.0 + i) for i in range(5))
    assert check_rate_limit(user_b, now=35.0)
