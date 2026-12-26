"""
Local development / packaged-app entry point.

Running this module starts the SparklVC desktop app:
- ensures local app data/config exist
- starts folder watching and capture services
- serves the local web UI on 127.0.0.1
- opens the UI and shows the tray icon

This file is also used as the PyInstaller entry script target.
"""

from sparklvc.platform.app import main


if __name__ == "__main__":
    # Delegate to the platform bootstrap so packaging and source runs behave the same.
    main()
