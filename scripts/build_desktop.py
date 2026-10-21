"""Build SDM Desktop: Python engine + native host (PyInstaller), Electron UI, then the installer.

Usage: .venv\\Scripts\\python.exe scripts/build_desktop.py [--skip-python] [--no-installer]
Output: desktop/release/win-unpacked (portable layout) and dist/SDM-Desktop-Setup-<version>-x64.exe
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"
UNPACKED = DESKTOP / "release" / "win-unpacked"
ISCC_CANDIDATES = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
    Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Inno Setup 6" / "ISCC.exe",
    Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Inno Setup 6" / "ISCC.exe",
]


def run(*args: str | Path, cwd: Path = ROOT) -> None:
    print(">", " ".join(str(a) for a in args), flush=True)
    subprocess.run([str(a) for a in args], cwd=cwd, check=True)


def build_python() -> str:
    """Interpreter for PyInstaller. A shared runtime that changes underneath the
    venv once shipped an OpenSSL that broke SSL in frozen apps, so prefer the
    dedicated work/buildenv (or SDM_BUILD_PYTHON)."""
    candidates = [os.environ.get("SDM_BUILD_PYTHON", ""), str(ROOT / "work" / "buildenv" / "Scripts" / "python.exe")]
    return next((c for c in candidates if c and Path(c).is_file()), sys.executable)


def selftest(engine: Path) -> None:
    """Fail the build if the packaged engine cannot create TLS contexts."""
    with tempfile.TemporaryDirectory() as data:
        process = subprocess.Popen([str(engine)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                   env={**os.environ, "LOCALAPPDATA": data})
        assert process.stdin and process.stdout
        process.stdin.write(json.dumps({"id": 1, "method": "selftest"}) + "\n")
        process.stdin.flush()
        answer = json.loads(process.stdout.readline())
        process.stdin.write(json.dumps({"id": 2, "method": "shutdown"}) + "\n")
        process.stdin.close()
        process.wait(30)
    if "error" in answer:
        raise SystemExit(f"Packaged engine self-test failed: {answer['error']}")
    print("engine self-test:", answer["result"], flush=True)


def main() -> None:
    version = json.loads((DESKTOP / "package.json").read_text(encoding="utf-8"))["version"]
    common = [build_python(), "-m", "PyInstaller", "--noconfirm", "--onefile", "--log-level", "WARN",
              "--paths", str(ROOT), "--distpath", "dist/desktop-backend",
              "--workpath", "build/desktop", "--specpath", "build",
              "--exclude-module", "customtkinter", "--exclude-module", "tkinter"]
    if "--skip-python" not in sys.argv:
        run(*common, "--name", "SDMBackend",
            "--hidden-import", "socksio", "--hidden-import", "truststore", "--collect-data", "certifi",
            "app/desktop_backend.py")
        run(*common, "--name", "SDMNativeHost", "--hide-console", "hide-early", "browser_extension/native_host/host.py")
    selftest(ROOT / "dist" / "desktop-backend" / "SDMBackend.exe")
    if not (DESKTOP / "node_modules").is_dir():
        run("npm.cmd", "ci", cwd=DESKTOP)
    run("npm.cmd", "run", "build", cwd=DESKTOP)
    pack = ["npx.cmd", "electron-builder", "--dir"]
    # Downloading Electron from GitHub is unreliable on some networks; reuse a
    # local runtime (SDM_ELECTRON_DIST or work/electron-dist) when present.
    electron_dist = Path(os.environ.get("SDM_ELECTRON_DIST", ROOT / "work" / "electron-dist"))
    if (electron_dist / "electron.exe").is_file():
        pack.append(f"--config.electronDist={electron_dist}")
    run(*pack, cwd=DESKTOP)

    # Mirror the installed layout: the extension lives next to SDM.exe.
    target = UNPACKED / "browser_extension"
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(ROOT / "browser_extension", target, ignore=shutil.ignore_patterns("__pycache__", "*.py", "*.template"))

    if "--no-installer" in sys.argv:
        return
    iscc = next((path for path in ISCC_CANDIDATES if path.is_file()), None)
    if iscc is None:
        print("Inno Setup 6 not found; skipping installer.")
        return
    run(iscc, f"/DMyAppVersion={version}", ROOT / "installer" / "sdm-desktop.iss")


if __name__ == "__main__":
    main()
