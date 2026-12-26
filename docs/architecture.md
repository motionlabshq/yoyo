# Architecture Overview (WIP)

This is a high-level map of the codebase to help new contributors orient quickly.

## Runtime flow

1. **Startup / platform layer** (`sparklvc/platform/`)
   - Loads config and local paths
   - Ensures single-instance behavior
   - Starts tray app and local web server

2. **Watch + capture** (`sparklvc/agent/`)
   - Watches the selected folder for design file changes
   - Waits for a save to stabilize (size/mtime/readability)
   - Copies the file into staging and stores it as an immutable object

3. **Storage** (`sparklvc/store/`)
   - SQLite database stores document/version metadata
   - Object store saves file bytes by SHA-256
   - Restore service verifies hashes and writes a new restored copy

4. **Preview generation** (`sparklvc/previews/`)
   - Produces preview images for supported formats
   - Computes visual diffs for comparison mode

5. **Web UI + API** (`sparklvc/web/`)
   - FastAPI app exposes local endpoints
   - Static HTML/CSS/JS frontend renders timeline and compare UI

6. **Backup / export** (`sparklvc/backup/`, `sparklvc/export/`)
   - Backup copies app data to a configured local destination
   - Export creates a portable history bundle

## Key modules

- `run_sparklvc.py` - local entry point
- `sparklvc/platform/app.py` - desktop app bootstrap
- `sparklvc/agent/watcher.py` - filesystem event filtering
- `sparklvc/agent/save_detector.py` - "save finished" detection and safe copy
- `sparklvc/agent/capture.py` - capture orchestration
- `sparklvc/store/database.py` - SQLite schema and queries
- `sparklvc/store/objects.py` - content-addressed object storage
- `sparklvc/store/restore.py` - verified restore-to-new-copy flow
- `sparklvc/web/app.py` - local API and static app wiring
- `sparklvc/web/static/*` - frontend UI

## Design constraints

- Local-first only
- No source file mutation
- No destructive restore
- Safe defaults for untrusted paths / host checks / tokenized writes
