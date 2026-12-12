import os
from types import SimpleNamespace

from conftest import WINDOWS_APP, _load_from_path


def _win_updater():
    return _load_from_path("win_updater", os.path.join(WINDOWS_APP, "updater.py"))


def test_frozen_exe_flashes_with_its_bundled_esptool(monkeypatch):
    mod = _win_updater()
    calls = []
    monkeypatch.setattr(mod, "state", SimpleNamespace(
        serial_port="COM3", disconnect_serial=lambda: None, reconnect_serial=lambda: None))
    monkeypatch.setattr(mod.sys, "frozen", True, raising=False)
    monkeypatch.setattr(mod.subprocess, "run", lambda argv, **kw: (
        calls.append(argv), SimpleNamespace(returncode=0, stderr="", stdout=""))[1])
    mod.flash_usb("fw.bin")
    assert calls[0][:2] == [mod.sys.executable, "--esptool"]
    assert calls[0][-2:] == ["0x10000", "fw.bin"]


def test_bundled_esptool_runner_reports_failure(monkeypatch):
    mod = _win_updater()
    seen = []

    def fake_main(argv):
        seen.append(argv)
        if argv == ["boom"]:
            raise RuntimeError("no chip")

    monkeypatch.setitem(mod.sys.modules, "esptool", SimpleNamespace(main=fake_main))
    monkeypatch.setattr(mod.sys, "stdout", None)
    assert mod.run_esptool(["version"]) == 0
    assert mod.run_esptool(["boom"]) == 2
    assert seen == [["version"], ["boom"]]
