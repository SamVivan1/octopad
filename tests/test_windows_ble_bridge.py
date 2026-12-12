"""Device identification for the Windows BLE bridge (bleak version shapes)."""

import asyncio
import threading
from types import SimpleNamespace

import pytest


class FakeDevice:
    def __init__(self, name=None, address="AA:BB:CC:DD:EE:FF",
                 metadata=None, details=None):
        self.name = name
        self.address = address
        if metadata is not None:
            self.metadata = metadata
        if details is not None:
            self.details = details


def test_uuids_from_metadata(ble_bridge):
    device = FakeDevice(metadata={"uuids": ["6F63746F-7061-4430-8001-000000000001"]})
    assert ble_bridge._device_uuids(device) == {"6f63746f-7061-4430-8001-000000000001"}


def test_uuids_from_bluez_details(ble_bridge):
    device = FakeDevice(details={"path": "/org/bluez/...", "props": {"UUIDs": [
        "0000fcf1-0000-1000-8000-00805f9b34fb",
        "6f63746f-7061-4430-8001-000000000001"]}})
    assert ble_bridge._device_uuids(device) == {
        "0000fcf1-0000-1000-8000-00805f9b34fb",
        "6f63746f-7061-4430-8001-000000000001",
    }


def test_uuids_from_winrt_details(ble_bridge):
    device = FakeDevice(details=SimpleNamespace(
        service_uuids=["6F63746F-7061-4430-8001-000000000001"]))
    assert ble_bridge._device_uuids(device) == {"6f63746f-7061-4430-8001-000000000001"}


def test_uuids_empty_when_no_advertisement(ble_bridge):
    assert ble_bridge._device_uuids(FakeDevice(details={"props": {}})) == set()


def test_is_pad_matches_service_uuid(ble_bridge):
    target = {"6f63746f-7061-4430-8001-000000000001"}
    device = FakeDevice(name="Renamed Pad", details={
        "props": {"UUIDs": ["6f63746f-7061-4430-8001-000000000001"]}})
    assert ble_bridge._is_pad(device, target)


def test_is_pad_matches_default_name(ble_bridge):
    assert ble_bridge._is_pad(FakeDevice(name="octopad"), set())


def test_is_pad_rejects_unknown_device(ble_bridge):
    assert not ble_bridge._is_pad(FakeDevice(name="Neighbour's Keyboard"), set())


def test_rejects_device_without_details(ble_bridge):
    assert not ble_bridge._is_pad(FakeDevice(name=None), set())


def test_split_events_keeps_host_replies(ble_bridge):
    events, rest = ble_bridge._split_events(
        "HOST:OK:2\n[DESKTOP] Button 1 -> SINGLE")
    assert events == ["HOST:OK:2", "[DESKTOP] Button 1 -> SINGLE"]
    assert rest == ""


def test_ota_link_round_trips_through_the_client(windows_ble_bridge):
    class Client:
        def __init__(self):
            self.writes = []

        async def write_gatt_char(self, char, data, response=True):
            self.writes.append((char, bytes(data), response))

        async def read_gatt_char(self, char):
            return bytearray(b"READY\x00")

    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    client = Client()
    link = windows_ble_bridge._OtaLink(loop, client, "ctrl", "data")
    try:
        link.write_control("MTU")
        link.write_data(b"abc")
        assert link.read_control() == "READY"
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join()
        loop.close()
    assert client.writes == [("ctrl", b"MTU", True), ("data", b"abc", True)]


def test_send_firmware_needs_a_connected_pad(ble_bridge):
    with pytest.raises(RuntimeError):
        ble_bridge().send_firmware(None, "fw.bin")


def test_bridge_reconnects_after_the_pad_drops(windows_ble_bridge, monkeypatch):
    """The pad reboots at the end of a firmware update; the app must come back."""
    monkeypatch.setattr(windows_ble_bridge, "_log", lambda message: None)
    bridge = windows_ble_bridge.BleBridge()
    bridge._running = True
    bridge._reconnect_delay = 0.01
    connections = []

    async def find():
        return object()

    async def connect(device):
        connections.append(device)
        if len(connections) == 1:
            bridge._on_disconnected()
        else:
            bridge._running = False
            bridge._signal_stop()

    bridge._find_device, bridge._connect = find, connect
    asyncio.run(asyncio.wait_for(bridge._main(), timeout=5))
    assert len(connections) == 2
