# Codex Integration Architecture for KHETRA

Status: proposed foundation  
Scope: repository-level Codex workflow and agent governance  
Decision principle: adopt useful Codex conventions without turning KHETRA into a collection of disconnected agent configs.

## 1. What we adopt

| Capability | KHETRA decision | Purpose |
|---|---|---|
| Root `AGENTS.md` | Adopt | Durable repository-wide rules |
| Nested `AGENTS.md` | Adopt when modules appear | Local rules for a specific module |
| `.agents/skills/` | Adopt | Reusable, task-specific workflows |
| `.codex/agents/*.toml` | Adopt selectively | Specialized Codex subagents |
| `.codex/config.toml` | Adopt conservatively | Trusted project runtime defaults |
| Hooks | Later phase | Automated lifecycle checks |
| Command rules | Later phase | Guardrails for risky shell commands |
| `AGENTS.override.md` | Exceptional use only | Temporary replacement of same-directory guidance |

## 2. Target repository layout

```text
ai-cube/
├── AGENTS.md
├── README.md
├── docs/
│   └── architecture/
│       ├── codex-integration.md
│       └── decisions/
├── .codex/
│   ├── config.toml                 # only reviewed project-safe defaults
│   ├── agents/
│   │   └── reviewer.toml           # optional Codex reviewer subagent
│   ├── rules/
│   │   └── default.rules           # add only after command policy is tested
│   └── hooks.json                  # add only with tested scripts
├── .agents/
│   └── skills/
│       ├── code-review/
│       │   ├── SKILL.md
│       │   └── references/
│       ├── data-quality/
│       │   └── SKILL.md
│       └── release-check/
│           └── SKILL.md
└── app/
    └── AGENTS.md                   # create when the application exists
```

This is a target layout, not a claim that these directories or features are already implemented.

## 3. Instruction hierarchy

- Personal preferences and machine-specific settings belong in the user's Codex home directory, not in this repository.
- Root `AGENTS.md` defines stable rules for the whole repository.
- A nested `AGENTS.md` adds scope-specific guidance for its directory.
- `AGENTS.override.md` replaces the same-directory instruction file; it is not an additive layer. Use sparingly and remove when no longer needed.
- `SKILL.md` contains a repeatable workflow that should load only when relevant.
- `.codex/config.toml` controls project-scoped Codex runtime settings and is loaded only for a trusted project. It must not contain credentials or machine-specific provider configuration.

## 4. Initial agent roles

Start with one reviewer subagent only. Do not create a large simulated team before there is code to review.

| Role | Responsibility | Boundary |
|---|---|---|
| Reviewer | Inspect diffs, identify defects, security risks, missing tests, and regressions | Read/review first; no autonomous deployment or merge |
| Architect (later) | Propose module boundaries and ADRs | Cannot silently rewrite accepted architecture |
| Implementer (later) | Make a scoped code change | Must follow repository guidance and report checks |
| Data Quality (later) | Validate imported data and lineage | Must respect Data Safety Layer and Stop-Kran |

These are logical roles, not separate servers. Keep the initial application architecture a modular monolith unless measured needs justify a change.

## 5. Skills to build first

1. `code-review`: inspect a diff, prioritize findings by severity, verify tests, and produce a concise report.
2. `data-quality`: validate file format, schema, missingness, duplicates, joins, provenance, and confidence before analysis.
3. `release-check`: check configuration, secrets, dependencies, tests, migration safety, and deployment readiness.

A skill should be created only when the workflow is repeatable. Keep each skill focused; put detailed checklists and examples in `references/`, not in the root instructions.

## 6. Hooks and command rules: defer until tested

Hooks can automate checks, but a hook is executable code and can block or alter a workflow. Add them only after:
- the event and expected input/output are understood;
- the script is versioned and reviewed;
- failure behavior is tested;
- the hook does not expose secrets or execute untrusted content;
- the user can understand how to disable or recover from it.

Command rules should be narrow and tested. Do not copy an internet ruleset wholesale or assume a rule is a complete security boundary. Codex sandboxing, approvals, connector permissions, and deployment controls remain separate layers.

## 7. KHETRA-specific non-negotiables

- Preserve the Data Safety Layer: intake validation, Data Passport, classification, lineage, confidence, Human Checkpoint, and Stop-Kran.
- Preserve the Command Planning Center: year → quarter → month → week → day → task → action, with plan/actual and forecast.
- Keep expense visibility: model/API usage, hosting, tools, and operator costs must be attributable to projects.
- Human approval is required for purchases, external publication, deployment, destructive changes, and consequential business actions.
- Agents must have explicit responsibilities and least-privilege access. A role description is not a security control.
- Keep a clear audit trail of inputs, decisions, tool actions, outputs, and approvals.

## 8. Implementation sequence

1. Confirm the repository baseline and protect the current branch.
2. Keep this root guidance short and stable.
3. Add one reviewer skill and reviewer subagent; test them on a small sample.
4. Add module-level instructions only when real modules exist.
5. Add lint/test automation and hooks only after the project has executable code.
6. Add MCP integrations only for concrete external workflows, with least privilege.
7. Record architecture changes as decision records in `docs/architecture/decisions/`.

## 9. Source alignment

This design follows current Codex customization concepts: project guidance, reusable skills, MCP connections, and specialized subagents. Exact configuration keys and hook event contracts must be checked against the current Codex documentation when implementation begins.
