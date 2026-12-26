# Install / Run (WIP)

This guide covers local development runs and the Windows packaged EXE flow.

## Windows (end users / packaged EXE)

1. Download `SparklVC.exe` from the project releases (when available).
2. Double-click the EXE.
3. On first launch, choose:
   - a watched folder (local, non-synced)
   - an optional backup folder (local, outside watched/app-data folders)
4. The app runs locally and opens the UI at `http://127.0.0.1:8765`.

Notes:
- The packaged app is designed for per-user install (no admin required).
- App data is stored under `%LOCALAPPDATA%\SparklVC`.
- Restored files are written as new copies outside the watched folder.

## Run from source (developers)

### Prerequisites

- Windows 10/11
- Python 3.12+ (3.14 tested in this workspace)
- PowerShell

### Setup

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Start the app

```powershell
.\.venv\Scripts\python.exe run_sparklvc.py
```

Then open `http://127.0.0.1:8765` if it does not open automatically.

## Build the Windows EXE

```powershell
.\.venv\Scripts\python.exe tools\build_installer.py
```

The build script uses PyInstaller and produces `SparklVC.exe` in the selected output directory.

## Troubleshooting (basic)

- If the UI does not open, check `%LOCALAPPDATA%\SparklVC\sparklvc.log`.
- If a folder cannot be selected, make sure it is local and not inside protected/app-data locations.
- If previews are missing, confirm the format is supported and the file was saved by the real design app.
