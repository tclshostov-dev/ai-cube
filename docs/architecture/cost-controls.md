# KHETRA cost controls — deferred requirements

Status: deferred. By the owner's instruction dated 2026-12-29, money and financial calculations are excluded from the current development scope. Do not implement tariff lookup, token-to-ruble estimates, spend ledgers, budget ceilings, or ROI calculations during the current requirements and core-functionality phase.

The general safety requirement remains: do not create uncontrolled loops or unbounded work; use technical safeguards such as bounded input, bounded output where supported, timeouts, cancellation, idempotency, request concurrency limits, and explicit owner approval for external actions. These are reliability and safety controls, not financial calculations.

When the owner explicitly reopens the financial scope, review current provider capabilities and tariffs before implementing any monetary accounting. Do not assume historical rates or limits are current.

No provider settings, balances, keys, billing configuration, or production environment were changed.