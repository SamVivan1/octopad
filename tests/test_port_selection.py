import os
import sys
from types import SimpleNamespace

import pytest
from serial.tools import list_ports

from conftest import WINDOWS_APP, _load_from_path


@pytest.fixture(autouse=True)
def pad_file(monkeypatch, tmp_path, linux_config):
    path = tmp_path / "pad"
    monkeypatch.setattr(linux_config, "PAD_ID_FILE", str(path))
    return path


@pytest.fixture(params=["linux", "windows"])
def module(request, monkeypatch, serial_listener):
    if request.param == "linux":
        return serial_listener
    monkeypatch.setitem(sys.modules, "platform_actions",
                        SimpleNamespace(execute_action=None))
    return _load_from_path("win_serial_listener",
                           os.path.join(WINDOWS_APP, "serial_listener.py"))


def _listener(module, monkeypatch, replies):
    listener = module.SerialDaemonListener()
    monkeypatch.setattr(listener, "_probe_port", replies.get)
    return listener


def test_only_espressif_usb_ports_are_candidates(module, monkeypatch):
    monkeypatch.setattr(list_ports, "comports", lambda: [
        SimpleNamespace(device="/dev/ttyUSB0", vid=0x1A86),
        SimpleNamespace(device="/dev/ttyS0", vid=None),
        SimpleNamespace(device="/dev/ttyACM0", vid=0x303A),
    ])
    assert module.SerialDaemonListener.list_available_ports() == ["/dev/ttyACM0"]


def test_a_single_silent_port_is_not_picked(module, monkeypatch):
    assert _listener(module, monkeypatch, {})._pick_port(["a"]) is None


def test_last_port_is_identified_again_before_reuse(module, monkeypatch):
    listener = _listener(module, monkeypatch, {"b": "OctoPad"})
    listener.last_connected_port, listener.device_name = "a", "OctoPad"
    assert listener._pick_port(["a", "b"]) == "b"


def test_a_port_that_never_answers_is_left_alone_until_replugged(module, monkeypatch):
    listener = module.SerialDaemonListener()
    probed = []
    monkeypatch.setattr(listener, "_probe_port", probed.append)
    for _ in range(5):
        listener._pick_port(["a"])
    assert len(probed) == module.PROBE_ATTEMPTS
    listener._pick_port([])  # unplugged
    listener._pick_port(["a"])
    assert len(probed) == module.PROBE_ATTEMPTS + 1


def test_identifying_the_pad_remembers_its_usb_serial(module, monkeypatch, pad_file):
    monkeypatch.setattr(list_ports, "comports", lambda: [
        SimpleNamespace(device="a", serial_number="OTHER", vid=0x303A),
        SimpleNamespace(device="b", serial_number="PAD", vid=0x303A)])
    _listener(module, monkeypatch, {"b": "OctoPad"})._pick_port(["a", "b"])
    assert pad_file.read_text() == "PAD"
