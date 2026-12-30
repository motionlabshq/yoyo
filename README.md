<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/yoyo-banner-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="assets/yoyo-banner-light.png" />
    <img src="assets/yoyo-banner-light.png" alt="Yoyo - local version history for design files" width="100%" />
  </picture>
</p>

# Yoyo (Open Source)

Yoyo is a local-first version history and visual comparison tool for design files.

It watches a folder you choose, captures immutable file versions when saves settle, and gives you a simple local web UI to compare versions side-by-side and restore a previous copy safely.

> Status: early open-source release. The code is usable, but APIs and UI details may change.

[Download Yoyo for Windows](https://github.com/motionlabshq/yoyo/releases/latest) · [Apache-2.0 License](LICENSE) · [Contributing](CONTRIBUTING.md)

## What it does

- **Automatic local capture**: detects stable saves and stores immutable version objects.
- **Visual comparison**: compare two versions with side-by-side view, overlay, and changed-pixel diff.
- **Safe restore**: restore creates a new copy outside the watched folder; originals are never overwritten.
- **Local-only by default**: runs on `127.0.0.1`, stores data under your local app data directory.
- **Windows-first desktop flow**: tray app + local browser UI, packaged as a per-user EXE.

## Supported formats

| Format | Capture | Preview / compare | Notes |
|---|---:|---:|---|
| `.afphoto`, `.afdesign`, `.af` | Yes | Yes | Verified with real Affinity files |
| `.psd`, `.psb` | Planned/in code path | Planned/in code path | Verify with files saved by real Adobe apps |
| `.ai` (PDF-compatible) | Planned/in code path | Planned/in code path | Verify with files saved by real Illustrator |

Only claim format support after testing files produced by the real application.

## Quick start (development)

### Requirements

- Windows 10/11 (primary target)
- Python 3.12+ (3.14 also used in development)
- Git

### Run from source

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_yoyo.py
```

The app starts a local server (default: `http://127.0.0.1:8765`) and opens the UI.

### Run tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

### Build Windows EXE

```powershell
.\.venv\Scripts\python.exe tools\build_installer.py
```

## How it works (high level)

1. **Watch** a selected folder for supported design files.
2. **Detect a real save** by waiting for file size/mtime to stabilize and confirming readability.
3. **Copy and hash** the file into an immutable content-addressed object store (SHA-256).
4. **Record metadata** in a local SQLite database (document, version, timestamps, preview status).
5. **Generate previews** for supported formats.
6. **Serve a local UI** for timeline browsing, comparison, restore, backup, and export.

## Project layout

```text
assets/     Yoyo brand logo and derived square mark
yoyo/
  agent/      File watching, save detection, capture/rescan
  store/      SQLite metadata DB, object store, restore logic
  previews/   Preview extraction and diff rendering
  web/        FastAPI app + static HTML/CSS/JS UI
  export/     History export bundle creation
  backup/     Local backup service/scheduler
  platform/   Windows app entry, config, tray, startup, installer helpers
tests/        Pytest test suite
docs/         Project docs (rough starter docs)
tools/        Build scripts
```

## Safety model

- Yoyo does **not** modify, move, rename, or delete source design files.
- Stored version objects are immutable and hash-verified.
- Restore writes a **new file** and never overwrites the original.
- The web API is local-host only and write actions require a session token.
- Preview/export failures should not block version capture.

## Configuration and data locations

Default local app data (Windows): `%LOCALAPPDATA%\Yoyo`

Typical contents:
- `yoyo.db` (SQLite metadata)
- `objects/` (immutable file objects)
- `previews/` (generated previews)
- `config.json` (local settings)
- `restored/` (restored copies)

## Docs

- [Docs index](docs/README.md)
- [Install / local run](docs/install.md)
- [Architecture overview](docs/architecture.md)
- [Development workflow](docs/workflow.md)
- [Security notes](docs/security.md)

## Contributing

Contributions are welcome. Please read:

- [CONTRIBUTING.md](CONTRIBUTING.md)
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- [SECURITY.md](SECURITY.md)

## License

Licensed under the [Apache License 2.0](LICENSE).

