# KHETRA cost controls — implementation decision

Status: design approved for implementation in the backend feature branch; no production enforcement is active yet.

## Goals

Protect the owner's ProxyAPI balance from accidental loops, repeated requests, oversized outputs, and uncontrolled concurrent work. Distinguish provider-reported usage, pre-request estimates, confirmed cost (if reliable), and the configured hard budget. Never present token counts or estimated ruble cost as an exact provider charge.

## Current safeguards

- Internal Bearer authentication is required for private API routes.
- Chat input has a configurable character limit (KHETRA_MAX_MESSAGE_CHARS, default 12,000).
- Provider timeout is configurable (PROXYAPI_TIMEOUT_SECONDS).
- The gateway performs no automatic retries.
- There is not yet a monthly spend ceiling or persistent request rate limit.

## Required design

1. **Persistent ledger**: store request ID, timestamp, project/client identifier, provider/model, prompt/completion token counts, status, latency, estimated cost, confirmed cost (nullable), and currency. Do not store prompts, API keys, or full provider responses.
2. **Atomic budget reservation**: reserve a conservative estimate before sending the provider request; reject new work if the monthly hard ceiling would be exceeded. Release unused reservation after the response. Reservation and budget check must be transactional to prevent concurrent requests bypassing the cap.
3. **Explicit pricing configuration**: input/output price per million tokens must be configured from the current provider tariff. No hard-coded or stale price defaults. If rates are missing, allow only a clearly configured token-only development mode; do not claim a ruble hard cap.
4. **Output bound**: configure a maximum completion-token count and pass it to the provider only after confirming the model/API parameter is supported. Do not silently assume provider defaults.
5. **Rate limits**: enforce per-client and global request limits using shared persistent state, not process-local memory. The current shared Bearer token cannot distinguish Telegram from HQ; introduce separate client credentials before per-client quotas.
6. **Failure handling**: record timeout/upstream errors, release reservations safely, and never retry automatically. Prevent duplicate accounting on repeated callbacks.
7. **Observability**: expose owner-only summaries for daily/monthly usage, reservations, rejected requests, and per-project spend. Never expose secrets or prompts.

## Initial owner limits

The previously selected ProxyAPI key budget is 200 RUB/month. This is an upstream account/key limit, not a KHETRA ledger. Keep both limits: KHETRA's own cap should be lower than the provider-side ceiling, leaving a safety margin. Do not set a new RUB cap until current tariffs and the exact desired monthly ceiling are confirmed in server configuration.

## Implementation sequence

1. Add SQLite-backed ledger and transaction tests (SQLite is suitable for a single-instance MVP; revisit PostgreSQL before multiple API replicas).
2. Add configurable pricing and monthly cap; fail closed for paid requests when required settings are absent.
3. Add conservative preflight reservation and post-response reconciliation.
4. Add client-specific credentials and shared rate limits.
5. Add owner-only usage summary endpoint and dashboard tile.
6. Test concurrency, restart recovery, missing configuration, provider timeout, and budget exhaustion.

## Deployment boundary

Nothing in this document changes ProxyAPI settings, server environment variables, account balance, or production behavior. A paid live smoke test requires separate approval.