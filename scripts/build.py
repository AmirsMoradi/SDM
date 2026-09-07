"""Validated Windows executable build automation."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*command: str) -> None:
    subprocess.run(command, cwd=ROOT, check=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-tests", action="store_true")
    parser.add_argument("--installer", action="store_true")
    parser.add_argument("--iscc", default="", help="Optional path to the Inno Setup compiler")
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError("SDM production builds require Python 3.12.")
    if not args.skip_tests:
        run(sys.executable, "-m", "pytest")
    run(sys.executable, "scripts/generate_icon.py")
    for directory in (ROOT / "build", ROOT / "dist"):
        if directory.exists():
            shutil.rmtree(directory)
    run(sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm", "sdm.spec")
    for executable in (ROOT / "dist" / "SDM.exe", ROOT / "dist" / "SDMNativeHost.exe"):
        if not executable.is_file() or executable.stat().st_size == 0:
            raise RuntimeError(f"Expected executable was not created: {executable}")
    if args.installer:
        iscc = args.iscc or shutil.which("ISCC.exe")
        if iscc and not Path(iscc).is_file():
            raise RuntimeError(f"Inno Setup compiler was not found: {iscc}")
        if not iscc:
            candidates = [
                Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
                Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
            ]
            iscc = str(next((path for path in candidates if path.exists()), ""))
        if not iscc:
            raise RuntimeError("Inno Setup 6 was not found. Install it or run without --installer.")
        run(iscc, "installer/sdm.iss")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
