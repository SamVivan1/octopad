import threading
from types import SimpleNamespace

import pytest
import updater

from octopad_update import usb


def _run_recorder(calls, returncode=0, stderr=""):
    def run(argv, **kw):
        calls.append(argv)
        with open(argv[-3], "rb") as handle:  # the otadata image, while it exists
            calls.append(handle.read())
        return SimpleNamespace(returncode=returncode, stderr=stderr, stdout="")
    return run


@pytest.fixture
def flashing(monkeypatch):
    calls = []
    monkeypatch.setattr(updater, "esptool_path", lambda: "/usr/bin/esptool")
    monkeypatch.setattr(updater.state, "disconnect_serial", lambda: calls.append("release"))
    monkeypatch.setattr(updater.state, "reconnect_serial", lambda: calls.append("reconnect"))
    monkeypatch.setattr(updater.state, "serial_port", None)
    monkeypatch.setattr(usb, "esp_ports", lambda: [])
    return calls


def test_writes_the_app_and_resets_the_boot_slot(monkeypatch, flashing):
    progress = []
    monkeypatch.setattr(updater.subprocess, "run", _run_recorder(flashing))
    updater.flash_usb("fw.bin", port="/dev/ttyACM0", on_progress=progress.append)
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
        updater.flash_usb("fw.bin", port="/dev/ttyACM0")
    assert flashing[-1] == "reconnect"


def test_finds_a_silent_pad_by_usb_id(monkeypatch, flashing):
    monkeypatch.setattr(usb, "esp_ports", lambda: ["/dev/ttyACM3"])
    monkeypatch.setattr(updater.subprocess, "run", _run_recorder(flashing))
    updater.flash_usb("fw.bin")
    assert flashing[1][4] == "/dev/ttyACM3"


def test_requires_a_port(flashing):
    with pytest.raises(updater.UpdaterError):
        updater.flash_usb("fw.bin")
    assert flashing == []


def test_cancel_before_starting(flashing):
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(updater.UpdaterError):
        updater.flash_usb("fw.bin", port="/dev/ttyACM0", cancel=cancel)
    assert flashing == []
