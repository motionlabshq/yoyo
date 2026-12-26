# Architecture Overview (WIP)

This is a high-level map of the codebase to help new contributors orient quickly.

## Runtime flow

1. **Startup / platform layer** (`yoyo/platform/`)
   - Loads config and local paths
   - Ensures single-instance behavior
   - Starts tray app and local web server

2. **Watch + capture** (`yoyo/agent/`)
   - Watches the selected folder for design file changes
   - Waits for a save to stabilize (size/mtime/readability)
   - Copies the file into staging and stores it as an immutable object

3. **Storage** (`yoyo/store/`)
   - SQLite database stores document/version metadata
   - Object store saves file bytes by SHA-256
   - Restore service verifies hashes and writes a new restored copy

4. **Preview generation** (`yoyo/previews/`)
   - Produces preview images for supported formats
   - Computes visual diffs for comparison mode

5. **Web UI + API** (`yoyo/web/`)
   - FastAPI app exposes local endpoints
   - Static HTML/CSS/JS frontend renders timeline and compare UI

6. **Backup / export** (`yoyo/backup/`, `yoyo/export/`)
   - Backup copies app data to a configured local destination
   - Export creates a portable history bundle

## Key modules

- `run_yoyo.py` - local entry point
- `yoyo/platform/app.py` - desktop app bootstrap
- `yoyo/agent/watcher.py` - filesystem event filtering
- `yoyo/agent/save_detector.py` - "save finished" detection and safe copy
- `yoyo/agent/capture.py` - capture orchestration
- `yoyo/store/database.py` - SQLite schema and queries
- `yoyo/store/objects.py` - content-addressed object storage
- `yoyo/store/restore.py` - verified restore-to-new-copy flow
- `yoyo/web/app.py` - local API and static app wiring
- `yoyo/web/static/*` - frontend UI

## Design constraints

- Local-first only
- No source file mutation
- No destructive restore
- Safe defaults for untrusted paths / host checks / tokenized writes
