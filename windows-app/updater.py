"""Windows side of the update flow."""

import os
import shutil
import subprocess  # noqa: F401 - patched by the tests
import sys

import state
from octopad_update import usb
from octopad_update.usb import UpdaterError


def esptool_path() -> str:
    path = shutil.which("esptool") or shutil.which("esptool.py")
    if path is None:
        raise UpdaterError("esptool is not installed")
    return path


def _esptool_command():
    if getattr(sys, "frozen", False):  # the .exe carries esptool itself (see main.py)
        return [sys.executable, "--esptool"]
    return [esptool_path()]


def run_esptool(argv) -> int:
    """``OctoPad.exe --esptool ...``: run the bundled esptool and exit."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:  # windowed executables have no console
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    try:
        import esptool

        esptool.main(argv)
    except Exception as exc:  # noqa: BLE001
        print(exc, file=sys.stderr)
        return 2
    return 0


def flash_usb(image_path, on_progress=None, cancel=None, port=None) -> None:
    usb.flash(_esptool_command(), state, image_path, on_progress, cancel, port)
