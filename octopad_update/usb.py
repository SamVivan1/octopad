"""USB flashing: the recovery path, and the only one for firmware without OTA."""

import os
import subprocess
import tempfile

ESPRESSIF_VID = 0x303A


class UpdaterError(Exception):
    pass


def esp_ports():
    """Serial ports of Espressif USB devices, including a pad that no longer answers."""
    from serial.tools import list_ports

    return [port.device for port in list_ports.comports() if port.vid == ESPRESSIF_VID]


def flash(command, state, image_path, on_progress=None, cancel=None, port=None) -> None:
    """Write ``image_path`` to the first app slot and boot from it.

    ``command`` is the esptool argv prefix; ``state`` owns the serial port.
    """
    port = port or state.serial_port
    if not port:
        candidates = esp_ports()
        port = candidates[0] if len(candidates) == 1 else None
    if not port:
        raise UpdaterError("connect the pad with a USB cable")
    if cancel is not None and cancel.is_set():
        raise UpdaterError("flashing was cancelled")  # esptool cannot stop halfway
    if on_progress is not None:
        on_progress(0.0)
    state.disconnect_serial()
    try:
        with tempfile.TemporaryDirectory() as folder:
            # Blank "otadata": after a wireless update the pad boots the second
            # slot and would ignore what is written to the first one.
            blank = os.path.join(folder, "otadata.bin")
            with open(blank, "wb") as handle:
                handle.write(b"\xff" * 0x2000)
            try:
                result = subprocess.run(
                    [*command, "--chip", "esp32c3", "--port", port, "write_flash",
                     "0xe000", blank, "0x10000", image_path],
                    capture_output=True, text=True, check=False, timeout=300)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise UpdaterError(f"could not run esptool: {exc}") from None
        if result.returncode != 0:
            raise UpdaterError("flashing failed: " + (result.stderr or result.stdout)[-400:])
        if on_progress is not None:
            on_progress(1.0)
    finally:
        state.reconnect_serial()
