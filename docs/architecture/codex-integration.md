# Codex Integration Architecture for KHETRA

Status: proposed foundation. Scope: repository-level Codex workflow and agent governance.

## Adopt
- Root `AGENTS.md` for repository-wide rules.
- Nested `AGENTS.md` only when real modules appear.
- `.agents/skills/` for repeatable task workflows.
- `.codex/agents/*.toml` selectively for specialized subagents.
- `.codex/config.toml` conservatively; never store credentials or machine-specific provider settings.
- Hooks and command rules are deferred until tested.

## Initial roles
Start with one reviewer only. Reviewer inspects diffs, defects, security risks, tests, and regressions; it cannot deploy or merge autonomously. Architect, implementer, and data-quality roles are later logical roles, not separate servers. Prefer a modular monolith until measured needs justify another design.

## First reusable workflows
1. `code-review`: inspect diffs, prioritize findings, verify tests.
2. `data-quality`: validate format, schema, missingness, duplicates, joins, provenance, and confidence.
3. `release-check`: inspect configuration, secrets, dependencies, tests, migrations, and deployment readiness.

Create skills only when workflows are repeatable. Hooks are executable code: understand and test event contracts, failure behavior, secret handling, and recovery before adoption.

## KHETRA requirements
- Preserve Data Safety Layer: intake validation, Data Passport, classification, lineage, confidence, Human Checkpoint, Stop-Kran.
- Preserve Command Planning Center: year → quarter → month → week → day → task → action, with plan/actual and forecast.
- Attribute model/API, hosting, tools, and operator costs to projects.
- Require owner approval for purchases, external publication, deployment, destructive changes, and consequential business actions.
- Enforce least privilege and maintain an audit trail.

## Sequence
1. Protect the current baseline.
2. Keep root guidance short.
3. Add one reviewer workflow and test it on a small sample.
4. Add module guidance only when modules exist.
5. Add automation only after executable code exists.
6. Add MCP integrations only for concrete workflows and least privilege.
7. Record architecture changes as decision records.

Exact Codex configuration keys and hook contracts must be checked against current documentation when implementation begins.
