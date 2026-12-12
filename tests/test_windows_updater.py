import os
from types import SimpleNamespace

from conftest import WINDOWS_APP, _load_from_path


def _win_updater():
    return _load_from_path("win_updater", os.path.join(WINDOWS_APP, "updater.py"))


def test_frozen_exe_flashes_with_its_bundled_esptool(monkeypatch):
    mod = _win_updater()
    calls = []
    monkeypatch.setattr(mod, "state", SimpleNamespace(
        disconnect_serial=lambda: None, reconnect_serial=lambda: None))
    monkeypatch.setattr(mod.sys, "frozen", True, raising=False)
    monkeypatch.setattr(mod.subprocess, "run", lambda argv, **kw: (
        calls.append(argv), SimpleNamespace(returncode=0, stderr="", stdout=""))[1])
    monkeypatch.setattr(mod.usb, "pad_port", lambda id_file: "COM3")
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


def test_silent_install_flags(monkeypatch):
    mod = _win_updater()
    calls = []
    monkeypatch.setattr(mod.subprocess, "Popen", lambda argv, **kw: calls.append((argv, kw)))
    mod.install_app(r"C:\tmp\OctoPad-Setup-2.9.0.exe")
    argv, kwargs = calls[0]
    assert argv == [r"C:\tmp\OctoPad-Setup-2.9.0.exe", "/SILENT", "/SUPPRESSMSGBOXES",
                    "/NORESTART", "/CLOSEAPPLICATIONS"]
    assert kwargs["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


def test_only_the_installed_copy_updates_itself(monkeypatch, tmp_path):
    mod = _win_updater()
    (tmp_path / "OctoPad.exe").write_bytes(b"")
    monkeypatch.setattr(mod.sys, "frozen", True, raising=False)
    monkeypatch.setattr(mod.sys, "executable", str(tmp_path / "OctoPad.exe"))
    monkeypatch.setattr(mod, "_install_dir", lambda: None)
    assert mod.install_mode() == "portable"
    monkeypatch.setattr(mod, "_install_dir", lambda: str(tmp_path))
    assert mod.install_mode() == "installed"
    # A portable .exe run next to an installed copy must not update that copy.
    monkeypatch.setattr(mod.sys, "executable", str(tmp_path / "dl" / "OctoPad.exe"))
    assert mod.install_mode() == "portable"
