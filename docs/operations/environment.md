# KHETRA environment configuration

The API reads configuration from environment variables at request time.

| Variable | Required | Default | Purpose |
|---|---:|---|---|
| `PROXYAPI_KEY` | For AI calls | — | ProxyAPI credential |
| `PROXYAPI_MODEL` | No | `openai/gpt-5.4-mini` | Default text model |
| `PROXYAPI_TIMEOUT_SECONDS` | No | `60` | Upstream request timeout |
| `KHETRA_API_TOKEN` | No | — | Optional bearer token protecting `POST /api/chat` |
| `KHETRA_MAX_MESSAGE_CHARS` | No | `12000` | Effective input limit; API schema has a hard ceiling of 12000 |

## Security notes

- Store real values in the deployment platform's secret manager or environment configuration.
- Never put real credentials in Git, Telegram messages, screenshots, or logs.
- If `KHETRA_API_TOKEN` is configured, trusted callers must send it as a bearer token. The current Telegram adapter has not yet been updated to send this header; enable the token only after that adapter is updated or Telegram requests will be rejected.
- The token is a shared-secret bootstrap measure, not a replacement for per-user authentication, token rotation, rate limiting, or audit logging.
- The current implementation does not enforce a global spend budget. That belongs to a later economics/usage-control stage.
