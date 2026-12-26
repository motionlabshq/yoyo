# Security Notes (WIP)

SparklVC is a local-first desktop application. Its security model is based on local-only access and safe file handling.

## Local-only assumptions

- The web server should bind to `127.0.0.1` only.
- Requests are expected to come from local browser contexts.
- Write operations require a session token.

## File safety rules

- Never modify, rename, move, or delete original design/source files.
- Restores must write to a new path and never overwrite existing targets.
- Exports/backups must reject unsafe destinations (e.g., watched folder, app-data folder, invalid locations).

## Data integrity

- Version objects are content-addressed by SHA-256.
- Stored objects should be verified before restore/export when applicable.
- Preview generation failures should not corrupt or block capture history.

## Reporting

See [../SECURITY.md](../SECURITY.md) for vulnerability reporting guidance.
