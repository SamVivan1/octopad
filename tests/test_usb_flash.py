import threading
from types import SimpleNamespace

import pytest
import updater
from serial.tools import list_ports

from octopad_update import usb


def _run_recorder(calls, returncode=0, stderr=""):
    def run(argv, **kw):
        calls.append(argv)
        with open(argv[-3], "rb") as handle:  # the otadata image, while it exists
            calls.append(handle.read())
        return SimpleNamespace(returncode=returncode, stderr=stderr, stdout="")
    return run


def _plug(monkeypatch, *devices):
    """Devices as (port, USB serial number); all are Espressif boards."""
    monkeypatch.setattr(list_ports, "comports", lambda: [
        SimpleNamespace(device=port, serial_number=number, vid=usb.ESPRESSIF_VID)
        for port, number in devices])


@pytest.fixture
def flashing(monkeypatch, tmp_path):
    """The pad "PAD" was identified before and is plugged in at /dev/ttyACM0."""
    calls = []
    monkeypatch.setattr(updater, "esptool_path", lambda: "/usr/bin/esptool")
    monkeypatch.setattr(updater.state, "disconnect_serial", lambda: calls.append("release"))
    monkeypatch.setattr(updater.state, "reconnect_serial", lambda: calls.append("reconnect"))
    monkeypatch.setattr(updater.config, "PAD_ID_FILE", str(tmp_path / "conf" / "pad"))
    _plug(monkeypatch, ("/dev/ttyACM0", "PAD"))
    usb.remember_pad("/dev/ttyACM0", updater.config.PAD_ID_FILE)
    return calls


def test_writes_the_app_and_resets_the_boot_slot(monkeypatch, flashing):
    progress = []
    monkeypatch.setattr(updater.subprocess, "run", _run_recorder(flashing))
    updater.flash_usb("fw.bin", on_progress=progress.append)
    assert flashing[0] == "release" and flashing[-1] == "reconnect"
    argv, otadata = flashing[1], flashing[2]
    assert argv[:6] == ["/usr/bin/esptool", "--chip", "esp32c3", "--port", "/dev/ttyACM0",
                        "write_flash"]
    assert argv[6] == "0xe000" and argv[-2:] == ["0x10000", "fw.bin"]
    assert otadata == b"\xff" * 0x2000
    assert progress[0] == 0.0 and progress[-1] == 1.0


def test_failure_reports_esptool_and_reconnects(monkeypatch, flashing):
    monkeypatch.setattr(updater.subprocess, "run",
                        _run_recorder(flashing, returncode=2, stderr="no chip"))
    with pytest.raises(updater.UpdaterError, match="no chip"):
        updater.flash_usb("fw.bin")
    assert flashing[-1] == "reconnect"


def test_finds_a_silent_pad_after_its_port_changed(monkeypatch, flashing):
    _plug(monkeypatch, ("/dev/ttyACM0", "OTHER"), ("/dev/ttyACM3", "PAD"))
    monkeypatch.setattr(updater.subprocess, "run", _run_recorder(flashing))
    updater.flash_usb("fw.bin")
    assert flashing[1][4] == "/dev/ttyACM3"


def test_never_flashes_another_board(monkeypatch, flashing):
    _plug(monkeypatch, ("/dev/ttyACM0", "OTHER"))  # took the pad's old port name
    with pytest.raises(updater.UpdaterError):
        updater.flash_usb("fw.bin")
    assert flashing == []


def test_never_flashes_before_a_pad_was_identified(monkeypatch, flashing, tmp_path):
    monkeypatch.setattr(updater.config, "PAD_ID_FILE", str(tmp_path / "missing"))
    with pytest.raises(updater.UpdaterError):
        updater.flash_usb("fw.bin")
    assert flashing == []


def test_cancel_before_starting(flashing):
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(updater.UpdaterError):
        updater.flash_usb("fw.bin", cancel=cancel)
    assert flashing == []
