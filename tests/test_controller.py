import hashlib
import json

from octopad_update import ota
from octopad_update.controller import UpdateController
from octopad_update.manifest import Asset, FirmwareAsset, Manifest


def _manifest(version="2.9.0", fw="2.9.0", min_app="2.8.0"):
    return Manifest(key_id="app-2026", schema=1, channel="stable", version=version,
                    released="2026-12-20T10:00:00Z", notes_url="https://x/notes",
                    app={"linux": Asset("https://x/a.deb", "a" * 64, 10),
                         "windows": Asset("https://x/a.exe", "b" * 64, 10)},
                    firmware=FirmwareAsset("https://x/f.bin", "c" * 64, 10, fw, min_app,
                                           "fw-2026", b"sig"))


def _make(tmp_path, manifest=None, **overrides):
    events = []
    kwargs = dict(platform="linux", current_version="2.8.0",
                  on_state=lambda **kw: events.append(kw), state_path=str(tmp_path / "u.json"),
                  feed_loader=lambda: manifest or _manifest(),
                  downloader=lambda url, sha256, size, **kw: "/nonexistent/verified",
                  quit=lambda: None)
    kwargs.update(overrides)
    return UpdateController(**kwargs), events


def test_reports_available_versions(tmp_path):
    controller, events = _make(tmp_path)
    controller.check()
    assert events[-1]["phase"] == "available"
    assert events[-1]["app_version"] == "2.9.0"
    assert events[-1]["firmware_version"] == "2.9.0"
    assert json.loads((tmp_path / "u.json").read_text())["last_check"] > 0


def test_no_update_for_the_same_version(tmp_path):
    controller, events = _make(tmp_path, manifest=_manifest(version="2.8.0", fw="2.8.0"))
    controller.check()
    assert events[-1]["phase"] == "idle"
    assert events[-1]["app_version"] is None


def test_dev_build_never_checks(tmp_path):
    def boom():
        raise AssertionError("fetched")
    controller, events = _make(tmp_path, feed_loader=boom,
                               current_version="2.8.0-0.dev.20261212.gabc1234")
    controller.check(manual=True)
    assert [event["phase"] for event in events] == ["dev"]


def test_install_app_uses_the_verified_path_then_quits(tmp_path):
    calls = []
    controller, events = _make(tmp_path, install_app=calls.append,
                               quit=lambda: calls.append("quit"))
    controller.check()
    controller.install_app()
    assert calls == ["/nonexistent/verified", "quit"]
    assert events[-1]["phase"] == "done"


def test_failed_install_reuses_the_download_and_rechecks_it(tmp_path):
    package = tmp_path / "a.deb"
    package.write_bytes(b"package")
    manifest = _manifest()
    manifest.app["linux"] = Asset("https://x/a.deb", hashlib.sha256(b"package").hexdigest(), 7)
    downloads = []

    def download(url, sha256, size, **kw):
        downloads.append(url)
        return str(package)

    def refuse(path):
        raise RuntimeError("authentication cancelled")

    controller, events = _make(tmp_path, manifest=manifest, downloader=download,
                               install_app=refuse)
    controller.check()
    controller.install_app()
    assert events[-1]["phase"] == "error"
    assert "cancelled" in events[-1]["message"]
    controller.install_app()
    assert len(downloads) == 1
    package.write_bytes(b"tampered")
    controller.install_app()
    assert len(downloads) == 2


def test_firmware_waits_for_the_new_hello(tmp_path):
    sent, versions = [], iter(["2.8.0", "2.8.0", "2.9.0"])
    controller, events = _make(
        tmp_path, pad_version_getter=lambda: next(versions),
        ble_ota=lambda asset, path, progress, cancel: sent.append(asset.version))
    controller.check()
    controller.install_firmware("ble")
    assert sent == ["2.9.0"]
    assert events[-1]["phase"] == "done"


def test_firmware_reports_a_pad_that_stays_old(tmp_path, monkeypatch):
    monkeypatch.setattr("octopad_update.controller.CONFIRM_TIMEOUT", 0)
    controller, events = _make(tmp_path, pad_version_getter=lambda: "2.8.0",
                               ble_ota=lambda *a: None)
    controller.check()
    controller.install_firmware("ble")
    assert events[-1]["phase"] == "error"
    assert "did not report" in events[-1]["message"]


def test_firmware_is_never_downgraded(tmp_path):
    sent = []
    controller, events = _make(tmp_path, pad_version_getter=lambda: "3.0.0",
                               ble_ota=lambda *a: sent.append(a), usb_flash=lambda *a: sent.append(a))
    controller.check()
    controller.install_firmware("ble")
    controller.install_firmware("usb")
    assert sent == [] and events[-1]["phase"] == "error"


def test_firmware_needing_a_newer_app_is_refused(tmp_path):
    sent = []
    controller, events = _make(tmp_path, manifest=_manifest(min_app="2.9.0"),
                               pad_version_getter=lambda: "2.8.0",
                               ble_ota=lambda *a: sent.append(a))
    controller.check()
    controller.install_firmware("ble")
    assert sent == [] and "app" in events[-1]["message"]


def test_cancel_returns_to_idle(tmp_path):
    def upload(asset, path, progress, cancel):
        controller.cancel()
        assert cancel.is_set()
        raise ota.OtaCancelled()

    controller, events = _make(tmp_path, pad_version_getter=lambda: "2.8.0", ble_ota=upload)
    controller.check()
    controller.install_firmware("ble")
    assert events[-1]["phase"] == "idle"
    assert events[-1]["message"] == "Update cancelled"


def test_error_phase_on_feed_failure(tmp_path):
    def boom():
        raise RuntimeError("offline")
    controller, events = _make(tmp_path, feed_loader=boom)
    controller.check()
    assert events[-1]["phase"] == "error"
    assert not (tmp_path / "u.json").exists()


def test_checks_once_at_every_start(tmp_path, monkeypatch):
    fetched = []

    class Stop(Exception):
        pass

    def sleep(seconds, naps=iter([None])):
        if seconds >= 3600:
            raise Stop

    controller, _ = _make(tmp_path, feed_loader=lambda: fetched.append(1) or _manifest())
    controller.check()  # checked moments ago
    monkeypatch.setattr("octopad_update.controller.time.sleep", sleep)
    try:
        controller._schedule()
    except Stop:
        pass
    assert len(fetched) == 2


def test_a_pad_that_appears_later_is_offered_the_firmware(tmp_path):
    pad = [None]
    controller, events = _make(tmp_path, manifest=_manifest(version="2.9.0"),
                               current_version="2.9.0", pad_version_getter=lambda: pad[0])
    controller.pad_changed()  # nothing checked yet
    assert events == []
    controller.check()
    assert events[-1]["phase"] == "idle"
    pad[0] = "2.8.0"
    controller.pad_changed()
    assert events[-1]["phase"] == "available"
    assert events[-1]["firmware_version"] == "2.9.0"
