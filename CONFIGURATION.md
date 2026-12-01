# Configuration

Default database: ~/.sagaastro/profiles.sqlite3 (override using --db).
Seven editable sections and a review step; blank means unknown (null).
The UI accepts typed numbers, text and true/false values. Fields use explicit
unit suffixes when applicable. Presets are names only in M0, not tuned
threshold bundles. No automatic deletion or sharing is implemented.

Profiles use UUIDs; config revisions use increasing integers and timestamps.
Transactions prevent partial revision writes; conflicting editors cannot
silently overwrite the newest revision. Archive hides a profile but retains
revision history. Database schema 1 is supported; unknown versions are refused,
not migrated. Local drafts, profile JSON exchange, revision restore and non-overwriting SQLite backup/recovery are implemented. Drafts must validate and stale revisions are rejected. Recovery is into a new file; open it with --db. Exports and backups may contain coordinates. Atomic publication uses hard links; unsupported filesystems fail closed. Per-field source provenance, full schema migrations and runtime application still require implementation. Do not enter credentials or secret
URLs in free-text fields. This release does not provide encryption at rest.
