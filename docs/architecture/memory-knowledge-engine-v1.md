# KHETRA Memory & Knowledge Engine V1

Status: implemented foundation in the feature branch; not deployed or connected to an external memory provider.

## Purpose
Store project knowledge in the existing SQLite database. Rooms are logical contexts inside one KHETRA system, not independent agents or services.

## Record contract
- Stable `logical_key` identifies a knowledge thread; each saved revision has a unique record ID and increasing version.
- Optional `project_id` links a record to an existing project.
- Optional `room_id` is one of architecture, laboratory, development, analytics, economics, library, control, operations.
- `record_type`: fact, decision, procedure, observation, reference.
- `content`: JSON object, maximum 12,000 UTF-8 bytes.
- Provenance: `source_kind`, optional `source_ref`, `created_by`, `created_at`.
- Confidence: low, medium, high.
- Classification: internal or confidential.
- A revision is a new row linked through `supersedes_id`; old versions remain readable and are not silently overwritten.

## API
- `POST /api/knowledge` — create a new knowledge thread or revision (when supersedes_id is supplied).
- `GET /api/knowledge` — bounded listing with optional project, room and record type filters.
- `GET /api/knowledge/search?q=...` — bounded literal text search.
- `GET /api/knowledge/{record_id}` — read one immutable version.
- `POST /api/knowledge/{record_id}/versions` — append a revision.

All endpoints require the existing Bearer authentication. Project IDs must exist. Room IDs and enumerated metadata are validated. SQL values are parameterized.

## Safety boundaries and limitations
- Stored content is data, not executable instructions; this module does not invoke models or execute stored procedures.
- No automatic import from external sources, embeddings, vector search, semantic ranking, user-level ACLs, retention purge, or deletion endpoint in V1.
- Search is literal SQLite LIKE search, not semantic search.
- Authentication currently distinguishes a valid bearer but does not yet provide a full multi-user identity/ACL model. The created_by field is therefore an explicit placeholder label, not proof of a human identity.
- Deployment and production security configuration remain separate, approval-gated work.

## Acceptance tests
Authentication, create/read/list/search, append-only versioning, project validation, room validation and payload-size rejection are covered by automated tests.
