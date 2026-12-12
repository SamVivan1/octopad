"""USB flashing: the recovery path, and the only one for firmware without OTA."""

import os
import re
import subprocess
import tempfile

ESPRESSIF_VID = 0x303A


class UpdaterError(Exception):
    pass


def _esp_devices():
    from serial.tools import list_ports

    return [port for port in list_ports.comports() if port.vid == ESPRESSIF_VID]


def esp_ports():
    """Serial ports of Espressif USB devices, the pad's chip among them."""
    return [port.device for port in _esp_devices()]


def remember_pad(port, id_file) -> None:
    """Store the USB serial number of the board on ``port``, identified as the pad."""
    number = next((p.serial_number for p in _esp_devices() if p.device == port), None)
    if number:
        _store(number, id_file)


def remember_ble_pad(address, id_file) -> None:
    """Same, for a pad identified over Bluetooth.

    On the ESP32-C3 the USB serial number is the base MAC and the Bluetooth
    address is that MAC with 2 added to the last octet.
    """
    if not re.fullmatch(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", address or ""):
        return
    base, last = address.upper().rsplit(":", 1)
    _store(f"{base}:{(int(last, 16) - 2) & 0xFF:02X}", id_file)


def _store(number, id_file) -> None:
    try:
        os.makedirs(os.path.dirname(id_file), exist_ok=True)
        with open(id_file, "w", encoding="utf-8") as handle:
            handle.write(number)
    except OSError as exc:  # only USB recovery needs it
        print(f"[DAEMON] Could not remember the pad's USB serial number: {exc}")


def pad_port(id_file):
    """Port of the remembered pad, even one that no longer answers, else None."""
    try:
        with open(id_file, encoding="utf-8") as handle:
            number = handle.read().strip()
    except OSError:
        return None
    return next((p.device for p in _esp_devices()
                 if number and p.serial_number == number), None)


def flash(command, state, image_path, id_file, on_progress=None, cancel=None) -> None:
    """Write ``image_path`` to the first app slot and boot from it.

    ``command`` is the esptool argv prefix; ``state`` owns the serial port.
    Only the board remembered in ``id_file`` is ever written: other ESP32-C3
    boards look identical to esptool.
    """
    port = pad_port(id_file)
    if not port:
        raise UpdaterError("connect the pad with a USB cable (USB recovery only writes "
                           "to a pad this computer has identified before)")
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
