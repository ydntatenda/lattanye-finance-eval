"""Version 1 launched every run on Modal at once from here. Version 2.1 does not: a run is one process
with resume, started with python -m mvw.serial, and nothing goes on paid GPUs until stage 0 (Inkling on
Tinker's free tier, seed 0, both modes) has finished end to end. See mvw/RUNBOOK.md. The version 1
launcher is at git tag mvw-v1.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def stage0_done(results: Path = ROOT / "mvw_results", family: str = "inkling", seed: int = 0) -> bool:
    return all((Path(results) / family / f"seed{seed}" / m / "DONE").exists() for m in ("stated", "verdict_only"))


def main():
    done = stage0_done()
    raise SystemExit(("Stage 0 has finished. " if done else "Stage 0 has not finished: nothing may run on paid GPUs yet. ") +
                     "Version 2.1 has no fan-out launcher. Start each run with python -m mvw.serial (mvw/RUNBOOK.md).")


if __name__ == "__main__":
    main()
