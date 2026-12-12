"""Windows side of the update flow."""

import os
import shutil
import subprocess
import sys

import config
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


def flash_usb(image_path, on_progress=None, cancel=None) -> None:
    usb.flash(_esptool_command(), state, image_path, config.PAD_ID_FILE,
              on_progress, cancel)


def _install_dir():
    """Where the installer put OctoPad, or None."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\OctoPad") as key:
            return winreg.QueryValueEx(key, "InstallDir")[0]
    except (ImportError, OSError):
        return None


def install_mode() -> str:
    """"installed" only when this process is the installer's own copy."""
    folder = _install_dir()
    if not folder or not getattr(sys, "frozen", False):
        return "portable"
    running = os.path.normcase(os.path.realpath(os.path.dirname(sys.executable)))
    installed = os.path.normcase(os.path.realpath(folder))
    return "installed" if running == installed else "portable"


def install_app(path: str) -> None:
    """Start the silent installer; the caller then quits so the exe can be replaced."""
    # Without the reset, the copy the installer launches would think it is a
    # child of this process and reuse its (vanishing) unpack directory.
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    try:
        subprocess.Popen([path, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                          "/CLOSEAPPLICATIONS"], close_fds=True, env=env)
    except OSError as exc:
        raise UpdaterError(f"could not start the installer: {exc}") from None
