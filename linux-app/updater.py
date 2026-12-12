"""Linux side of the update flow."""

import os
import shutil
import subprocess

import config
import state
from octopad_update import usb
from octopad_update.usb import UpdaterError


def esptool_path() -> str:
    path = shutil.which("esptool") or shutil.which("esptool.py")
    if path is None:
        raise UpdaterError("esptool is not installed")
    return path


def flash_usb(image_path, on_progress=None, cancel=None) -> None:
    usb.flash([esptool_path()], state, image_path, config.PAD_ID_FILE,
              on_progress, cancel)


def install_mode() -> str:
    """Only the Debian package updates itself; a checkout updates via git."""
    return "deb" if os.path.realpath(__file__).startswith("/usr/lib/octopad/") else "source"


def relaunch() -> None:
    try:
        # Single-instance app: wait (at most 30 s) for this process to be gone.
        wait = (f"i=0; while kill -0 {os.getpid()} 2>/dev/null && [ $i -lt 150 ]; "
                "do sleep 0.2; i=$((i+1)); done; exec /usr/bin/octopad")
        subprocess.Popen(["/bin/sh", "-c", wait],
                         start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass  # the update is installed; the user can start the app by hand


def install_app(path: str) -> None:
    try:
        result = subprocess.run(["pkexec", "apt-get", "install", "-y", path],
                                capture_output=True, text=True, check=False)
    except OSError as exc:
        raise UpdaterError(f"could not start the installer: {exc}") from None
    if result.returncode in (126, 127):  # pkexec: dismissed or not authorised
        raise UpdaterError("installation was cancelled")
    if result.returncode != 0:
        raise UpdaterError("installation failed: " + result.stderr.strip()[-400:])
    relaunch()
