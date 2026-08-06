"""Load the bundled Tcl/Tk runtime before tkinter imports _tkinter on Windows."""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path


if sys.platform == "win32" and hasattr(sys, "_MEIPASS"):
    bundle_root = Path(sys._MEIPASS)
    # Keep the directory handle alive for the lifetime of the process.
    _tk_dll_directory = os.add_dll_directory(str(bundle_root))
    for dll_name in ("zlib1.dll", "tcl86t.dll", "tk86t.dll"):
        ctypes.WinDLL(str(bundle_root / dll_name))
