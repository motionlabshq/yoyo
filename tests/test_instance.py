from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from sparklvc.platform.instance import InstanceLock


def test_instance_lock_excludes_a_separate_process_and_releases_cleanly(
    tmp_path: Path,
) -> None:
    path = tmp_path / "app" / "sparklvc.lock"
    first = InstanceLock(path)
    second = InstanceLock(path)

    assert first.acquire() is True
    script = (
        "import sys; from pathlib import Path; "
        "from sparklvc.platform.instance import InstanceLock; "
        "lock = InstanceLock(Path(sys.argv[1])); "
        "acquired = lock.acquire(); print(acquired); lock.release()"
    )
    result = subprocess.run(
        [sys.executable, "-c", script, str(path)],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        check=True,
        text=True,
        timeout=15,
    )
    assert result.stdout.strip() == "False"
    assert second.acquire() is False

    first.release()
    assert second.acquire() is True
    second.release()
