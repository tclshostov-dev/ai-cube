# KHETRA Shared Workspace

This directory is the durable, version-controlled working room for the KHETRA project.

It is a shared project workspace in GitHub, not a live execution sandbox, private model memory, or a separate 1 GB server. It stores reviewed documents, reusable instructions, experiments, and decision records.

## Areas

- `library/` — stable knowledge, references, reusable templates, and approved project materials.
- `sandbox/` — isolated-by-convention experiments, prototypes, and test notes. Experimental work must not be treated as production.
- `decisions/` — accepted decisions and their rationale.
- `logs/` — concise work records and checkpoints.

## Rules

1. Do not store passwords, API keys, access tokens, private credentials, or sensitive personal data.
2. Do not treat an experiment as approved production functionality.
3. Every experiment should state its purpose, status, risks, and next step.
4. Promote useful sandbox results into the library only after review.
5. Keep files small and focused; link to large external artifacts rather than committing archives or datasets.
6. Do not deploy, publish, spend money, delete data, or change permissions without explicit user approval.

## Status labels

- `idea` — proposed, not tested.
- `experiment` — being tested.
- `review` — awaiting independent review.
- `approved` — accepted for reuse.
- `archived` — retained for history, not active.
