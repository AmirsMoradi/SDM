# -*- mode: python ; coding: utf-8 -*-
import os
import shutil
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

customtkinter_data = collect_data_files("customtkinter")
hidden = collect_submodules("customtkinter") + collect_submodules("tkinter") + [
    "tkinter", "_tkinter", "tkinter.filedialog", "tkinter.messagebox", "tkinter.simpledialog",
    "winotify", "pystray._win32",
]

# Some embedded Python distributions ship Tcl/Tk DLLs but omit the script
# libraries. Prefer the active Python installation and fall back to Git for
# Windows' complete, compatible Tcl/Tk 8.6 resources.
program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
git_root = program_files / "Git" / "mingw64"
git_tcl_dll = git_root / "bin" / "tcl86.dll"
git_tk_dll = git_root / "bin" / "tk86.dll"
git_zlib_dll = git_root / "bin" / "zlib1.dll"
use_git_tk = all(path.is_file() for path in (git_tcl_dll, git_tk_dll, git_zlib_dll))
tcl_candidates = (
    [(git_root / "lib" / "tcl8.6", git_root / "lib" / "tk8.6")]
    if use_git_tk else []
) + [
    (Path(sys.base_prefix) / "tcl" / "tcl8.6", Path(sys.base_prefix) / "tcl" / "tk8.6"),
]
tcl_root, tk_root = next(
    ((tcl, tk) for tcl, tk in tcl_candidates if (tcl / "init.tcl").is_file() and (tk / "tk.tcl").is_file()),
    (None, None),
)
if tcl_root is None or tk_root is None:
    raise RuntimeError("A complete Tcl/Tk 8.6 script library is required to package SDM.")
tkinter_source = Path(sys.base_prefix) / "Lib" / "tkinter"
if not (tkinter_source / "__init__.py").is_file():
    raise RuntimeError("The Python tkinter package is required to package SDM.")
tk_data = [
    (str(tcl_root), "_tcl_data"),
    (str(tk_root), "_tk_data"),
    (str(tkinter_source), "tkinter"),
]
icon = "assets/icons/sdm.ico"

application = Analysis(
    ["app/main.py"], pathex=["."], binaries=[], datas=customtkinter_data + tk_data,
    hiddenimports=hidden, hookspath=[], hooksconfig={}, runtime_hooks=["installer/runtime_tk.py"],
    excludes=[], noarchive=False,
)
if use_git_tk:
    tk_runtime = Path("build") / "tk-runtime"
    tk_runtime.mkdir(parents=True, exist_ok=True)
    staged = {
        "tcl86t.dll": git_tcl_dll,
        "tk86t.dll": git_tk_dll,
        "zlib1.dll": git_zlib_dll,
    }
    for destination, source in staged.items():
        shutil.copyfile(source, tk_runtime / destination)
    replaced_names = set(staged)
    application.binaries = [
        entry for entry in application.binaries if entry[0].lower() not in replaced_names
    ] + [
        (destination, str((tk_runtime / destination).resolve()), "BINARY")
        for destination in staged
    ]
application_pyz = PYZ(application.pure)
application_exe = EXE(
    application_pyz, application.scripts, application.binaries, application.datas, [],
    name="SDM", debug=False, bootloader_ignore_signals=False, strip=False, upx=True,
    console=False, icon=icon, version="installer/version_info.txt",
)

native = Analysis(
    ["browser_extension/native_host/host.py"], pathex=["."], binaries=[], datas=[],
    hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=["customtkinter"], noarchive=False,
)
native_pyz = PYZ(native.pure)
native_exe = EXE(
    native_pyz, native.scripts, native.binaries, native.datas, [],
    name="SDMNativeHost", debug=False, bootloader_ignore_signals=False, strip=False,
    upx=True, console=True, hide_console="hide-early", icon=icon,
)
