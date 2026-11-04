"""Write results/environment.txt: installed packages, GPU, Python and code version.

Run by setup.sh after installation, so every result can be traced to the exact environment.
"""
from __future__ import annotations

import platform
import subprocess
import sys
from datetime import datetime, timezone

from .common import DATA_ROOT, RESULTS, ROOT


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=120).stdout.strip() or "(no output)"
    except (OSError, subprocess.SubprocessError) as e:
        return f"(not available: {e})"


def main() -> int:
    parts = [
        f"written: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        f"python: {sys.version.split()[0]} on {platform.platform()}",
        f"code commit: {_run(['git', 'rev-parse', 'HEAD'])}",
        "", "## nvidia-smi", _run(["nvidia-smi"]),
        "", "## pip freeze", _run([sys.executable, "-m", "pip", "freeze"]),
    ]
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "environment.txt").write_text("\n".join(parts) + "\n")
    # exact versions of everything installed, so the run can be reproduced
    (DATA_ROOT / "requirements.lock.txt").write_text(_run([sys.executable, "-m", "pip", "freeze"]) + "\n")
    print(f"wrote {RESULTS / 'environment.txt'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
