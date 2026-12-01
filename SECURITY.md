# Security and privacy

M0 has no network or capture code. Storage is local and not encrypted. Do not
put observer credentials or secret URLs into any text fields. The profile DB
may include precise site coordinates; never commit or publish it. Configuration
validation uses an allowlist of known fields and SQLite parameter binding.
Automatic deletion and external sharing are disabled by default. Future
network features must honor explicit permission and avoid transmitting exact
site coordinates by default. Backups, recovery, credential storage, and a
formal threat model are pending.
