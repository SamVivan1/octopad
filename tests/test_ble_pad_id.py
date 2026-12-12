import importlib
from types import SimpleNamespace

import pytest

from octopad_update import usb

HELLO = "HELLO:OCTOPAD:OctoPad:v2.9.0"


def test_ble_address_maps_to_the_usb_serial_number(tmp_path):
    path = tmp_path / "pad"
    usb.remember_ble_pad("9c:cc:01:82:8a:7a", str(path))
    assert path.read_text() == "9C:CC:01:82:8A:78"
    usb.remember_ble_pad("9C:CC:01:82:8A:01", str(path))  # only the last octet wraps
    assert path.read_text() == "9C:CC:01:82:8A:FF"


@pytest.mark.parametrize("address", [None, "", "4A1B-uuid-on-macos"])
def test_unusable_ble_address_is_ignored(tmp_path, address):
    usb.remember_ble_pad(address, str(tmp_path / "pad"))
    assert not (tmp_path / "pad").exists()


@pytest.mark.parametrize("platform", ["linux", "windows"])
def test_hello_over_ble_remembers_the_pad(platform, request, monkeypatch, tmp_path,
                                          linux_config):
    path = tmp_path / "pad"
    monkeypatch.setattr(linux_config, "PAD_ID_FILE", str(path))
    if platform == "linux":
        pytest.importorskip("gi")
        bridge = importlib.import_module("ble_bridge").BleBridge()
        bridge._device_path = "/org/bluez/hci0/dev_9C_CC_01_82_8A_7A"
    else:
        bridge = request.getfixturevalue("ble_bridge")()
        bridge._client = SimpleNamespace(address="9C:CC:01:82:8A:7A")
    bridge._feed_line(HELLO)
    assert path.read_text() == "9C:CC:01:82:8A:78"
