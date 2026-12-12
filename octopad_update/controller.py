"""The update flow shared by both apps.

``check``, ``install_app`` and ``install_firmware`` block; UIs call them through
``run``. ``on_state`` is called from whatever thread is doing the work.
"""

import hashlib
import json
import random
import threading
import time

from . import download, feed, ota, semver

CONFIRM_TIMEOUT = 90


def _sha256(path) -> str:
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(65536), b""):
                digest.update(block)
    except OSError:
        return ""
    return digest.hexdigest()


def _newer(candidate, current) -> bool:
    """Like ``semver.is_newer``; an unknown ``current`` counts as older."""
    try:
        return semver.is_newer(candidate, current)
    except (TypeError, ValueError):
        return True


def _older(candidate, current) -> bool:
    try:
        return semver.compare(candidate, current) < 0
    except ValueError:
        return False


class UpdateController:
    def __init__(self, *, platform, current_version, on_state, state_path, install_app=None,
                 ble_ota=None, usb_flash=None, pad_version_getter=None,
                 feed_loader=feed.load_manifest, downloader=download.download_verified,
                 check_interval_s=86400, quit=None):
        self.platform = platform
        self.current_version = current_version
        self.manifest = None
        self.phase = "idle"
        self._on_state = on_state
        self._state_path = state_path
        self._install_app = install_app
        self._ble_ota = ble_ota
        self._usb_flash = usb_flash
        self._pad_version = pad_version_getter or (lambda: None)
        self._feed_loader = feed_loader
        self._downloader = downloader
        self._interval = check_interval_s
        self._quit = quit
        self._busy = threading.Lock()
        self._cancel = threading.Event()
        self._files = {}  # sha256 -> verified download, kept for a retry
        self._app_version = self._firmware_version = None

    # ----------------------------------------------------------------- public
    def start(self) -> None:
        """Check shortly after startup, then at most once per interval."""
        threading.Thread(target=self._schedule, name="update-check", daemon=True).start()

    def run(self, operation, *args) -> None:
        threading.Thread(target=operation, args=args, name="update", daemon=True).start()

    def cancel(self) -> None:
        self._cancel.set()

    def pad_changed(self) -> None:
        """The pad connected or reported a version: re-evaluate, without network."""
        if self.manifest is not None and self.phase in ("idle", "available"):
            self._exclusive(self._offer)

    def check(self, manual=False) -> None:
        if semver.is_dev(self.current_version):
            self._emit("dev", "Development builds do not check for updates")
            return
        self._exclusive(self._check)

    def install_app(self) -> None:
        self._exclusive(self._update_app)

    def install_firmware(self, transport="ble") -> None:
        self._exclusive(self._update_firmware, transport)

    # --------------------------------------------------------------- internal
    def _emit(self, phase, message="", progress=0.0) -> None:
        self.phase = phase
        self._on_state(phase=phase, message=message, progress=progress,
                       app_version=self._app_version,
                       firmware_version=self._firmware_version,
                       notes_url=self.manifest.notes_url if self.manifest else None)

    def _exclusive(self, operation, *args) -> None:
        if not self._busy.acquire(blocking=False):
            return  # one operation at a time (double clicks, scheduled checks)
        try:
            self._cancel.clear()
            operation(*args)
        except (download.DownloadCancelled, ota.OtaCancelled):
            self._emit("idle", "Update cancelled")
        except Exception as exc:  # noqa: BLE001 - a worker thread must not die silently
            self._emit("error", str(exc) or type(exc).__name__)
        finally:
            self._busy.release()

    def _last_check(self) -> float:
        try:
            with open(self._state_path, encoding="utf-8") as handle:
                return float(json.load(handle)["last_check"])
        except (OSError, ValueError, KeyError, TypeError):
            return 0.0

    def _schedule(self) -> None:
        time.sleep(random.uniform(5, 60))  # jitter: not everyone at once
        self.check()  # once per start, so the page is never stale after a restart
        while True:
            time.sleep(3600)
            if time.time() - self._last_check() >= self._interval:
                self.check()

    def _check(self) -> None:
        self._emit("checking", "Checking for updates")
        self.manifest = self._feed_loader()
        try:
            with open(self._state_path, "w", encoding="utf-8") as handle:
                json.dump({"last_check": time.time()}, handle)
        except OSError:
            pass  # only means we check again sooner
        self._offer()

    def _offer(self) -> None:
        firmware = self.manifest.firmware
        self._app_version = (self.manifest.version
                             if _newer(self.manifest.version, self.current_version) else None)
        pad = self._pad_version() or self.current_version
        self._firmware_version = (firmware.version
                                  if firmware and _newer(firmware.version, pad) else None)
        if self._app_version or self._firmware_version:
            self._emit("available", "An update is available")
        else:
            self._emit("idle", "OctoPad is up to date")

    def _progress(self, phase, message, start, end):
        """A ``(done, total)`` callback mapped to ``start..end``, one emit per percent."""
        last = [-1]

        def report(done, total):
            percent = int((start + (end - start) * done / total) * 100) if total else 0
            if percent != last[0]:
                last[0] = percent
                self._emit(phase, message, percent / 100)

        return report

    def _fetch(self, asset, end):
        cached = self._files.get(asset.sha256)
        if cached and _sha256(cached) == asset.sha256:
            return cached
        report = self._progress("downloading", "Downloading", 0.0, end)
        report(0, 1)
        path = self._downloader(asset.url, sha256=asset.sha256, size=asset.size,
                                on_progress=report, cancel=self._cancel)
        self._files[asset.sha256] = path
        return path

    def _update_app(self) -> None:
        if self.manifest is None or self._install_app is None:
            raise RuntimeError("no app update can be installed from here")
        asset = self.manifest.app.get(self.platform)
        if asset is None or not _newer(self.manifest.version, self.current_version):
            raise RuntimeError("there is no newer app for this computer")
        path = self._fetch(asset, 0.5)
        self._emit("installing", "Installing", 0.5)
        self._install_app(path)
        self._emit("done", "Installed, restarting", 1.0)
        if self._quit is not None:
            self._quit()

    def _update_firmware(self, transport) -> None:
        asset = self.manifest.firmware if self.manifest else None
        send = self._ble_ota if transport == "ble" else self._usb_flash
        if asset is None or send is None:
            raise RuntimeError("no firmware update is available")
        if semver.is_newer(asset.min_app, self.current_version):
            raise RuntimeError(f"update the app to {asset.min_app} first")
        pad = self._pad_version()
        if transport == "ble":
            if not pad:
                raise RuntimeError("the pad has not reported its firmware version yet")
            if not _newer(asset.version, pad):
                raise RuntimeError("the pad is already up to date")
        elif pad and _older(asset.version, pad):
            # USB is also the recovery path, so the same version may be rewritten.
            raise RuntimeError("the pad has newer firmware than this release")
        path = self._fetch(asset, 0.3)
        report = self._progress("installing", "Updating the pad, keep it powered", 0.3, 1.0)
        report(0, 1)
        if transport == "ble":
            send(asset, path, report, self._cancel)
        else:
            send(path, lambda fraction: report(fraction, 1), self._cancel)
        self._emit("installing", "Waiting for the pad to restart", 1.0)
        deadline = time.monotonic() + CONFIRM_TIMEOUT
        while self._pad_version() != asset.version:
            if time.monotonic() >= deadline:
                raise RuntimeError("the pad did not report the new version")
            time.sleep(1)
        self._firmware_version = None
        self._emit("done", f"Pad updated to {asset.version}", 1.0)
