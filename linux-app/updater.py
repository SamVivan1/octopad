"""Linux side of the update flow."""

import shutil
import subprocess  # noqa: F401 - patched by the tests

import state
from octopad_update import usb
from octopad_update.usb import UpdaterError


def esptool_path() -> str:
    path = shutil.which("esptool") or shutil.which("esptool.py")
    if path is None:
        raise UpdaterError("esptool is not installed")
    return path


def flash_usb(image_path, on_progress=None, cancel=None, port=None) -> None:
    usb.flash([esptool_path()], state, image_path, on_progress, cancel, port)
