# App and Firmware Updates Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship signed in-app updates for the desktop app on Linux and Windows, and wireless BLE firmware updates triggered from the app, with a safe USB migration path for existing pads.

**Architecture:** One shared pure-Python package (`octopad_update/`) owns the update feed, manifest verification, semver, verified downloads, the OTA upload state machine and the update controller. Each app supplies a thin platform adapter (`updater.py`: install, relaunch, esptool) and a BLE link (`ble_bridge.py`). The firmware gains a small OTA GATT service in `ota.cpp` that writes the inactive app slot and only commits after the streamed SHA-256 matches an ECDSA signature over `version + "\n" + image`.

**Tech Stack:** Python 3.10+/3.12, `cryptography`, `urllib`, GTK4/Libadwaita, PySide6/bleak, BlueZ D-Bus, ESP32-C3 Arduino core 3.3.5, NimBLE-Arduino 2.5.2, mbedtls, GitHub Actions, Inno Setup.

**Spec:** `docs/superpowers/specs/2026-12-12-app-firmware-updates-design.md`

## Global Constraints

- ESP32-C3, core `esp32:esp32@3.3.5`, NimBLE `NimBLE-Arduino@2.5.2`, FQBN `esp32:esp32:esp32c3:CDCOnBoot=cdc`, partition scheme `default` (no change, no migration).
- Signatures: ECDSA P-256 with SHA-256, DER encoded, base64 in JSON.
- Manifest: `schema` 1, `channel` `"stable"`, top-level `key_id`; app signs manifests, firmware key signs `version + "\n" + image bytes`.
- Stable channel only; development builds (`-0.dev`) never offer updates; snapshots never publish `latest.json`.
- HTTPS only; verify the manifest signature before reading any field used for an install decision; never install on hash mismatch.
- No automatic installs; every install starts from a user action.
- NVS contents (keymaps, timings, name, bonds) survive every update path.
- One version everywhere: `VERSION`, `firmware_version.h`, app descriptor, manifest asset names.
- Linux self-update only for the `.deb` install under `/usr/lib/octopad`; checkout copies show "update via git".
- Windows self-update only for the per-user Inno install (`HKCU\Software\OctoPad\InstallDir`); portable exe stays manual.
- New dependencies only: `python3-cryptography`, `esptool` (Linux); `cryptography`, `esptool` (Windows).
- Firmware OTA: 4 KB flash writes, MTU request 517, data characteristic write-with-response, control characteristic write+read.
- OTA only on a bonded and encrypted link.

## Review Focus

- A manifest with a valid signature whose asset `sha256`/`size` does not match the downloaded bytes: the app must refuse to install and leave the running app untouched.
- A feed response that is an HTML error page, truncated JSON, or over the size cap: the check must fail into the `error` phase without crashing or blocking the UI thread.
- `2.10.0` vs `2.9.0`, `2.9.0` vs `2.9.0-0.dev...`, and a downgrade attempt: ordering must be correct and the pad must reject a lower version.
- Losing power, BLE disconnecting, or cancelling mid-OTA: the pad must still boot the old firmware with the keymap and bonds intact.
- Running from a git checkout or the portable Windows exe: the updater must not install a second copy or overwrite the checkout.

---

### Task 1: One product version everywhere

**Files:**
- Create: `scripts/set_version.py`, `firmware_version.h`
- Modify: `octopad.ino:26` (replace the hardcoded define with an include), `.github/workflows/build.yml` (three "Stamp the build version" steps), `tests/test_version.py`
- Test: `tests/test_set_version.py`

**Interfaces:**
- Produces: `python3 scripts/set_version.py <version> [--root DIR]` writes `<root>/VERSION` and `<root>/firmware_version.h`; `--check` exits 0 when they agree and 2 when they drift.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_set_version.py
import subprocess, sys, os

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "scripts", "set_version.py")

def test_script_writes_version_and_header(tmp_path):
    subprocess.run([sys.executable, SCRIPT, "2.9.1", "--root", str(tmp_path)], check=True)
    assert (tmp_path / "VERSION").read_text().strip() == "2.9.1"
    assert (tmp_path / "firmware_version.h").read_text().strip() == \
        '#define FIRMWARE_VERSION "2.9.1"'

def test_check_detects_drift(tmp_path):
    subprocess.run([sys.executable, SCRIPT, "2.9.1", "--root", str(tmp_path)], check=True)
    assert subprocess.run([sys.executable, SCRIPT, "--check", "--root", str(tmp_path)]).returncode == 0
    (tmp_path / "VERSION").write_text("2.9.2\n")
    assert subprocess.run([sys.executable, SCRIPT, "--check", "--root", str(tmp_path)]).returncode == 2
```

- [ ] **Step 2: Run it and watch it fail**

Run: `python3 -m pytest tests/test_set_version.py -q`
Expected: FAIL — `scripts/set_version.py` does not exist.

- [ ] **Step 3: Implement the script and switch the build to it**

`set_version.py` takes the version (not `--check`), rejects anything that is not `\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?`, and writes both files. Then replace the three `echo "${{ needs.version.outputs.asset }}" > VERSION` steps in `build.yml` with `python3 scripts/set_version.py "${{ needs.version.outputs.asset }}"`, create `firmware_version.h` with `2.8.0`, and in `octopad.ino` replace the `#define FIRMWARE_VERSION` line with `#include "firmware_version.h"`. Update `tests/test_version.py` to read the header (regex `#define\s+FIRMWARE_VERSION\s+"([^"]+)"`).

- [ ] **Step 4: Run the tests**

Run: `python3 -m pytest tests/test_version.py tests/test_set_version.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/set_version.py firmware_version.h octopad.ino .github/workflows/build.yml tests/test_set_version.py tests/test_version.py
git commit -m "build: generate the firmware version from VERSION"
```

---

### Task 2: Update keys, semver and manifest verification

**Files:**
- Create: `octopad_update/__init__.py`, `octopad_update/semver.py`, `octopad_update/manifest.py`, `octopad_update/keys.py`, `scripts/gen_signing_keys.py`, `firmware_public_key.h`
- Modify: `tests/conftest.py` (repo root on `sys.path`, a `signing_key` fixture), `scripts/check.sh`, `.github/workflows/lint.yml` (pyflakes + `cryptography`), `linux-app/run.sh`, `windows-app/run.bat` (export the repo root on `PYTHONPATH`)
- Test: `tests/test_semver.py`, `tests/test_manifest.py`, `tests/test_gen_signing_keys.py`

**Interfaces:**
- Produces: `octopad_update.semver.{parse, compare, is_newer, is_dev}`; `octopad_update.manifest.{ManifestError, Asset, FirmwareAsset, Manifest, parse}`; `octopad_update.keys.APP_PUBLIC_KEYS: dict[str, bytes]` (key id → DER SubjectPublicKeyInfo); `python3 scripts/gen_signing_keys.py --out DIR [--c-header PATH] KEY_ID...` prints a JSON map of key id → base64 public key and writes `<id>.key.pem` with mode 0600.
- `parse(data: bytes, signature: bytes, app_keys: Mapping[str, bytes]) -> Manifest` verifies the DER signature over the exact `data` bytes, then validates: `schema == 1`, `channel == "stable"`, `key_id` present in `app_keys`, top-level version parseable, every asset URL `https://`, `sha256` 64 lowercase hex, `0 < size <= 268435456`; firmware optional with `version`, `min_app`, `key_id`, base64 `signature`.

- [ ] **Step 1: Write the failing semver tests**

```python
# tests/test_semver.py
import pytest
from octopad_update import semver

def test_orders_numeric_parts():
    assert semver.is_newer("2.10.0", "2.9.9")
    assert not semver.is_newer("2.9.0", "2.9.0")
    assert not semver.is_newer("2.8.9", "2.9.0")

def test_prerelease_sorts_below_its_release():
    assert semver.is_newer("2.9.0", "2.9.0-0.dev.20261212.gabc1234")
    assert not semver.is_newer("2.9.0-0.dev.20261212.gabc1234", "2.9.0")

def test_dev_build_is_detected():
    assert semver.is_dev("2.8.0-0.dev.20261212.gabc1234")
    assert not semver.is_dev("2.9.0")

def test_invalid_version_rejected():
    with pytest.raises(ValueError):
        semver.parse("2.9")
```

- [ ] **Step 2: Run it and watch it fail**

Run: `python3 -m pytest tests/test_semver.py -q`
Expected: FAIL — no module `octopad_update`.

- [ ] **Step 3: Implement `semver.py`**

`parse` returns `(major, minor, patch, prerelease_tuple)` and raises `ValueError` for anything but `X.Y.Z[-pre][+build]`. `compare` follows semver 2.0: numeric identifiers compare numerically, alphanumeric lexically, a prerelease sorts below the release. `is_dev` is true when the prerelease starts with `0.dev` or the build metadata is exactly `dev`.

- [ ] **Step 4: Write the failing manifest tests**

```python
# tests/test_manifest.py
import base64, json, pytest
from octopad_update import manifest

def _doc(**overrides):
    doc = {
        "schema": 1, "channel": "stable", "key_id": "app-2026",
        "version": "2.9.0", "released": "2026-12-20T10:00:00Z",
        "notes_url": "https://github.com/SamVivan1/octopad/releases/tag/v2.9.0",
        "app": {
            "linux": {"url": "https://github.com/x/octopad_2.9.0_all.deb",
                      "sha256": "a" * 64, "size": 100},
            "windows": {"url": "https://github.com/x/OctoPad-Setup-2.9.0.exe",
                        "sha256": "b" * 64, "size": 200},
        },
        "firmware": {
            "version": "2.9.0", "min_app": "2.9.0",
            "url": "https://github.com/x/octopad_2.9.0_firmware.bin",
            "sha256": "c" * 64, "size": 300,
            "key_id": "fw-2026", "signature": base64.b64encode(b"sig").decode(),
        },
    }
    doc.update(overrides)
    return json.dumps(doc).encode()

def test_accepts_signed_manifest(signing_key):
    sign, pub = signing_key
    data = _doc()
    m = manifest.parse(data, sign(data), {"app-2026": pub})
    assert m.version == "2.9.0"
    assert m.app["linux"].size == 100
    assert m.firmware.key_id == "fw-2026"

def test_rejects_tampered_manifest(signing_key):
    sign, pub = signing_key
    data = _doc()
    with pytest.raises(manifest.ManifestError):
        manifest.parse(_doc(version="9.9.9"), sign(data), {"app-2026": pub})

def test_rejects_unknown_key_id(signing_key):
    sign, pub = signing_key
    data = _doc(key_id="app-2019")
    with pytest.raises(manifest.ManifestError):
        manifest.parse(data, sign(data), {"app-2026": pub})

@pytest.mark.parametrize("bad", [
    {"app": {"linux": {"url": "http://x/y.deb", "sha256": "a" * 64, "size": 1}}},
    {"app": {"linux": {"url": "https://x/y.deb", "sha256": "A" * 64, "size": 1}}},
    {"schema": 2},
])
def test_rejects_bad_fields(signing_key, bad):
    sign, pub = signing_key
    data = _doc(**bad)
    with pytest.raises(manifest.ManifestError):
        manifest.parse(data, sign(data), {"app-2026": pub})
```

Add to `tests/conftest.py`:

```python
@pytest.fixture
def signing_key():
    """A throwaway P-256 key: (sign(data) -> DER signature, public DER)."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    pub = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return (lambda data: key.sign(data, ec.ECDSA(hashes.SHA256()))), pub
```

- [ ] **Step 5: Implement `manifest.py` and `keys.py`**

Verify with `serialization.load_der_public_key` + `public_key.verify(signature, data, ec.ECDSA(hashes.SHA256()))`, converting any exception into `ManifestError("manifest signature is not valid")` without echoing attacker-controlled text. Convert JSON decode errors and missing/mistyped fields into `ManifestError` too, so a captive-portal HTML page in the feed never escapes as a `JSONDecodeError`. Validate before returning. `keys.py` starts as `APP_PUBLIC_KEYS: dict[str, bytes] = {}` and is filled by Step 7.

- [ ] **Step 6: Write and implement `scripts/gen_signing_keys.py`**

Test:

```python
# tests/test_gen_signing_keys.py
import base64, json, os, stat, subprocess, sys

def test_writes_private_key_and_prints_public_key(tmp_path):
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "scripts", "gen_signing_keys.py")
    out = subprocess.run([sys.executable, script, "--out", str(tmp_path), "app-2026"],
                         check=True, capture_output=True, text=True)
    pem = tmp_path / "app-2026.key.pem"
    assert stat.S_IMODE(pem.stat().st_mode) == 0o600
    public = json.loads(out.stdout)
    assert len(base64.b64decode(public["app-2026"])) > 60
```

Implementation: `ec.generate_private_key(ec.SECP256R1())`, write PKCS8 PEM with `BestAvailableEncryption`? No passphrase — the file is protected by mode 0600 and lives outside the repo. Print `json.dumps({key_id: base64(DER SPKI)})` and, when `--c-header` is given, write `firmware_public_key.h` with `static const unsigned char FIRMWARE_PUBLIC_KEY_DER[] = {...};` and `static const unsigned int FIRMWARE_PUBLIC_KEY_DER_LEN = ...;` from the last key id.

- [ ] **Step 7: Generate the real keys and embed the public halves**

Run once, outside the repository:

```bash
python3 scripts/gen_signing_keys.py --out ~/.config/octopad/keys \
  --c-header firmware_public_key.h fw-2026
python3 scripts/gen_signing_keys.py --out ~/.config/octopad/keys app-2026
```

Paste the printed base64 into `APP_PUBLIC_KEYS` in `octopad_update/keys.py` (`{"app-2026": base64.b64decode("...")}`) and commit `firmware_public_key.h`. The private PEMs stay in `~/.config/octopad/keys/` and become the `APP_SIGNING_KEY` / `FIRMWARE_SIGNING_KEY` CI secrets (Task 14). Add `*.key.pem` to `.gitignore`. Confirm the embedded key loads and no private key is tracked:

```bash
python3 -c "from octopad_update import keys; print(sorted(keys.APP_PUBLIC_KEYS))"
git status --short '*.pem'
```

Expected: `['app-2026']` and an empty `git status` output.

- [ ] **Step 8: Wire the shared package into tooling**

`tests/conftest.py`: insert `ROOT` into `sys.path`. `scripts/check.sh`: add `(cd "$REPO_ROOT" && "$PY" -m pyflakes octopad_update/*.py scripts/*.py)`. `lint.yml` test job: `pip install pytest pyserial cryptography` and a pyflakes step for `octopad_update`/`scripts`. `linux-app/run.sh`: `export PYTHONPATH="$SCRIPT_DIR/..${PYTHONPATH:+:$PYTHONPATH}"` before exec. `windows-app/run.bat`: `set "PYTHONPATH=%~dp0..;%PYTHONPATH%"`.

- [ ] **Step 9: Run the tests**

Run: `python3 -m pytest tests/test_semver.py tests/test_manifest.py tests/test_gen_signing_keys.py -q`
Expected: PASS.

- [ ] **Step 10: Commit**

```bash
git add octopad_update scripts/gen_signing_keys.py firmware_public_key.h firmware_version.h \
        tests/conftest.py tests/test_semver.py tests/test_manifest.py tests/test_gen_signing_keys.py \
        scripts/check.sh .github/workflows/lint.yml linux-app/run.sh windows-app/run.bat .gitignore
git commit -m "feat(update): verify signed update manifests"
```

---

### Task 3: Feed fetch and verified download

**Files:**
- Create: `octopad_update/feed.py`, `octopad_update/download.py`
- Test: `tests/test_feed.py`, `tests/test_download.py`

**Interfaces:**
- Produces: `feed.FEED_URL`, `feed.SIGNATURE_URL`, `feed.FeedError`, `feed.fetch(url, timeout=15.0, limit=65536) -> bytes`, `feed.load_manifest(fetcher=fetch) -> Manifest`.
- Produces: `download.DownloadError`, `download.DownloadCancelled`, `download.download_verified(url, sha256, size, dest_dir=None, on_progress=None, cancel=None, opener=None) -> str`.

- [ ] **Step 1: Write the failing feed tests**

```python
# tests/test_feed.py
import json, pytest
from octopad_update import feed

def test_loads_and_verifies_manifest(signing_key, monkeypatch):
    sign, pub = signing_key
    body = json.dumps({
        "schema": 1, "channel": "stable", "key_id": "app-2026", "version": "2.9.0",
        "released": "2026-12-20T10:00:00Z", "notes_url": "https://x/y",
        "app": {"linux": {"url": "https://x/a.deb", "sha256": "a" * 64, "size": 1}},
    }).encode()
    monkeypatch.setattr(feed, "APP_PUBLIC_KEYS", {"app-2026": pub})
    m = feed.load_manifest(fetcher=lambda url, **kw: sign(body) if url.endswith(".sig") else body)
    assert m.version == "2.9.0"

def test_rejects_tampered_body(signing_key, monkeypatch):
    sign, pub = signing_key
    monkeypatch.setattr(feed, "APP_PUBLIC_KEYS", {"app-2026": pub})
    with pytest.raises(feed.FeedError):
        feed.load_manifest(fetcher=lambda url, **kw: sign(b"other") if url.endswith(".sig") else b"{}")

def test_refuses_oversized_response():
    with pytest.raises(feed.FeedError):
        feed.fetch("https://example.com/x", opener=lambda url, timeout: type("R", (), {
            "read": lambda self, n: b"x" * n, "headers": {"Content-Length": "10000000"},
            "__enter__": lambda self: self, "__exit__": lambda *a: None})())

def test_rejects_an_html_body(signing_key, monkeypatch):
    sign, pub = signing_key
    monkeypatch.setattr(feed, "APP_PUBLIC_KEYS", {"app-2026": pub})
    html = b"<html>captive portal</html>"
    with pytest.raises(feed.FeedError):
        feed.load_manifest(fetcher=lambda url, **kw: sign(html) if url.endswith(".sig") else html)
```

- [ ] **Step 2: Run it and watch it fail**

Run: `python3 -m pytest tests/test_feed.py -q`
Expected: FAIL — no module `octopad_update.feed`.

- [ ] **Step 3: Implement `feed.py`**

`FEED_URL = "https://github.com/SamVivan1/octopad/releases/latest/download/latest.json"`, `SIGNATURE_URL = FEED_URL + ".sig"`. `fetch` sets `User-Agent: OctoPad/<version>`, a timeout, and reads at most `limit` bytes, rejecting a larger `Content-Length` or body with `FeedError`. `load_manifest` fetches body and signature and calls `manifest.parse(body, sig, APP_PUBLIC_KEYS)`, wrapping `ManifestError`, `URLError` and `TimeoutError` in `FeedError`. Do not catch `KeyboardInterrupt`.

- [ ] **Step 4: Write the failing download tests**

```python
# tests/test_download.py
import hashlib, io, os, threading, pytest
from octopad_update import download

class _Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False

def test_verifies_and_returns_path(tmp_path):
    data = b"hello update"
    seen = []
    path = download.download_verified(
        "https://x/OctoPad-Setup-2.9.0.exe", hashlib.sha256(data).hexdigest(), len(data),
        dest_dir=str(tmp_path), opener=lambda url, timeout: _Resp(data),
        on_progress=lambda done, total: seen.append((done, total)))
    assert open(path, "rb").read() == data
    assert seen[-1] == (len(data), len(data))
    assert oct(path) & 0o777 == 0o600

def test_rejects_hash_mismatch(tmp_path):
    with pytest.raises(download.DownloadError):
        download.download_verified("https://x/f.bin", "0" * 64, 4,
                                   dest_dir=str(tmp_path), opener=lambda url, timeout: _Resp(b"data"))

def test_rejects_a_short_body(tmp_path):
    with pytest.raises(download.DownloadError):
        download.download_verified("https://x/f.bin", "0" * 64, 10,
                                   dest_dir=str(tmp_path), opener=lambda url, timeout: _Resp(b"short"))

def test_cancel_removes_partial(tmp_path):
    cancel = threading.Event(); cancel.set()
    with pytest.raises(download.DownloadCancelled):
        download.download_verified("https://x/f.bin", "0" * 64, 4, dest_dir=str(tmp_path),
                                   cancel=cancel, opener=lambda url, timeout: _Resp(b"data"))
    assert list(tmp_path.iterdir()) == []

def test_temp_dir_is_private():
    data = b"abc"
    path = download.download_verified("https://x/f.bin", hashlib.sha256(data).hexdigest(), 3,
                                      opener=lambda url, timeout: _Resp(data))
    assert oct(os.path.dirname(path)) & 0o777 == 0o700
    os.remove(path); os.rmdir(os.path.dirname(path))

def oct(path):  # module-level helper
    return os.stat(path).st_mode
```

- [ ] **Step 5: Run it and watch it fail**

Run: `python3 -m pytest tests/test_download.py -q`
Expected: FAIL — `download_verified` not defined.

- [ ] **Step 6: Implement `download.py`**

`dest_dir=None` → `tempfile.mkdtemp(prefix="octopad-update-")` (mkdtemp is 0700); otherwise create it with `0o700`. Stream in 64 KiB blocks into `<name>.part`, hashing as it goes, calling `on_progress(total_read, size)`; stop after exactly `size` bytes and fail if the stream ends early or exceeds `size`. Check `cancel` between blocks. On success `os.chmod(path, 0o600)` and `os.replace(part, path)`. On any failure delete the part file (and the temp dir when this call created it), except on success. Derive the filename from the URL path with `os.path.basename`, falling back to `update.bin`.

- [ ] **Step 7: Run the tests**

Run: `python3 -m pytest tests/test_feed.py tests/test_download.py -q`
Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add octopad_update/feed.py octopad_update/download.py tests/test_feed.py tests/test_download.py
git commit -m "feat(update): fetch the signed feed and verify downloads"
```

---

### Task 4: OTA protocol and upload state machine

**Files:**
- Create: `octopad_update/ota.py`
- Test: `tests/test_ota_protocol.py`

**Interfaces:**
- Produces: `OTA_CTRL_UUID = "6f63746f-7061-4430-8001-000000000004"`, `OTA_DATA_UUID = "6f63746f-7061-4430-8001-000000000005"`, `OtaError(code: str)`, `OtaCancelled`, `OtaTimeout`, `begin_command(version, size, sha256, key_id, signature: bytes) -> str`, `chunk_size(mtu: int) -> int`, `iter_chunks(path, size, chunk) -> Iterator[bytes]`, `parse_status(text) -> tuple[str, int | None]`, and `upload(link, asset, path, on_progress=None, cancel=None) -> None` where `link` provides `write_control(str)`, `read_control() -> str`, `write_data(bytes)`.

- [ ] **Step 1: Write the failing protocol tests**

```python
# tests/test_ota_protocol.py
import threading, pytest
from octopad_update import ota

class FakeLink:
    def __init__(self, script, mtu=247):
        self.script = list(script); self.mtu = mtu
        self.control, self.data, self.status = [], [], "MTU:%d" % mtu
    def write_control(self, text):
        self.control.append(text)
        if text == "MTU": self.status = "MTU:%d" % self.mtu
        elif text == "BEGIN" or text.startswith("BEGIN "): self.status = "READY"
        elif text == "END": self.status = self.script.pop(0)
        elif text == "ABORT": self.status = "ABORTED"
    def read_control(self): return self.status
    def write_data(self, chunk): self.data.append(chunk)

def _asset(tmp_path, data=b"x" * 5000):
    p = tmp_path / "fw.bin"; p.write_bytes(data)
    return type("A", (), {"version": "2.9.1", "size": len(data),
                          "sha256": __import__("hashlib").sha256(data).hexdigest(),
                          "key_id": "fw-2026", "signature": b"sig"})(), str(p)

def test_begin_command_format():
    assert ota.begin_command("2.9.1", 10, "a" * 64, "fw-2026", b"sig") == \
        "BEGIN 10 " + "a" * 64 + " 2.9.1 fw-2026 c2ln"

def test_chunk_size_follows_mtu():
    assert ota.chunk_size(23) == 20
    assert ota.chunk_size(247) == 244
    assert ota.chunk_size(517) == 514

@pytest.mark.parametrize("text,expected", [
    ("READY", ("READY", None)), ("MTU:517", ("MTU", 517)),
    ("RECV:4096", ("RECV", 4096)), ("OK", ("OK", None)),
    ("ERR:SIG", ("ERR", None)), ("ABORTED", ("ABORTED", None)),
])
def test_parse_status(text, expected):
    assert ota.parse_status(text) == expected

def test_upload_happy_path(tmp_path):
    asset, path = _asset(tmp_path)
    link = FakeLink(["OK"])
    progress = []
    ota.upload(link, asset, path, on_progress=lambda d, t: progress.append(d))
    assert link.control[1].startswith("BEGIN ")
    assert b"".join(link.data) == b"x" * 5000
    assert all(len(c) <= 244 for c in link.data)
    assert progress[-1] == 5000

def test_upload_reports_error_and_aborts(tmp_path):
    asset, path = _asset(tmp_path)
    link = FakeLink(["ERR:SIG"])
    with pytest.raises(ota.OtaError) as err:
        ota.upload(link, asset, path)
    assert err.value.code == "SIG"

def test_upload_cancel_sends_abort(tmp_path):
    asset, path = _asset(tmp_path)
    cancel = threading.Event(); cancel.set()
    link = FakeLink(["OK"])
    with pytest.raises(ota.OtaCancelled):
        ota.upload(link, asset, path, cancel=cancel)
    assert "ABORT" in link.control
```

- [ ] **Step 2: Run it and watch it fail**

Run: `python3 -m pytest tests/test_ota_protocol.py -q`
Expected: FAIL — no module `octopad_update.ota`.

- [ ] **Step 3: Implement `ota.py`**

`begin_command` joins `BEGIN`, `size`, `sha256`, `version`, `key_id`, base64 of the DER signature with single spaces. `chunk_size` clamps to `max(20, min(mtu - 3, 514))`. `parse_status` splits on the first `:`. `upload`:

1. write `MTU`, read status, require `MTU:<n>`;
2. write `begin_command`, read, require `READY` (else raise `OtaError(code)`);
3. stream `iter_chunks`; before each chunk check `cancel` → write `ABORT` and raise `OtaCancelled`; call `on_progress(sent, total)` after each write;
4. write `END`, then poll `read_control()` every 0.1 s for up to 120 s until `OK`/`ERR:*`; `RECV:*` is ignored;
5. on any write exception, attempt `ABORT` once and re-raise.

`iter_chunks(path, size, chunk)` reads exactly `size` bytes in `chunk`-sized pieces and raises `OtaError("SIZE")` if the file is shorter.

- [ ] **Step 4: Run the tests**

Run: `python3 -m pytest tests/test_ota_protocol.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add octopad_update/ota.py tests/test_ota_protocol.py
git commit -m "feat(ota): add the verified BLE upload protocol"
```

---

### Task 5: Firmware OTA service

**Files:**
- Create: `ota.h`, `ota.cpp`
- Modify: `octopad.ino` (`#include "ota.h"`, call `ota::setup(pServer)` at the end of `setupBLE()`, call `ota::loop()` in `loop()`, early-return in `updateLED()` while `ota::active()`)
- Test: `tests/test_firmware_ota_source.py`

**Interfaces:**
- Produces: `void ota::setup(NimBLEServer*)`, `void ota::loop()`, `bool ota::active()`; NVS namespace `otameta`, key `min_version`; control characteristic `...0004` (`WRITE|WRITE_ENC|READ|READ_ENC`), data characteristic `...0005` (`WRITE|WRITE_ENC`).

- [ ] **Step 1: Write the failing source test**

```python
# tests/test_firmware_ota_source.py
import os, re
from octopad_update import ota

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def test_ota_module_uses_the_app_protocol():
    src = open(os.path.join(ROOT, "ota.cpp"), encoding="utf-8").read()
    assert ota.OTA_CTRL_UUID in src
    assert ota.OTA_DATA_UUID in src
    assert "RECV:%" in src and "ERR:" in src and "MTU:" in src

def test_rollback_override_uses_c_linkage():
    src = open(os.path.join(ROOT, "ota.cpp"), encoding="utf-8").read()
    assert re.search(r'extern\s+"C"\s+bool\s+verifyRollbackLater\s*\(\s*\)', src)
    assert "esp_ota_mark_app_valid_cancel_rollback" in src

def test_firmware_calls_the_ota_hooks():
    src = open(os.path.join(ROOT, "octopad.ino"), encoding="utf-8").read()
    assert '#include "ota.h"' in src
    assert "ota::setup(" in src
    assert "ota::loop()" in src
```

- [ ] **Step 2: Run it and watch it fail**

Run: `python3 -m pytest tests/test_firmware_ota_source.py -q`
Expected: FAIL — `ota.cpp` missing.

- [ ] **Step 3: Implement `ota.h` / `ota.cpp`**

Constants: `OTA_SECTOR 4096`, `OTA_IDLE_TIMEOUT_MS 30000`, `OTA_TASK_STACK 4096`, queue depth 2. State: `Preferences prefs`, `esp_ota_handle_t handle`, `const esp_partition_t* target`, `mbedtls_sha256_context hash`, `char version[24]`, `key_id[16]`, `uint8_t signature[80]`, `size_t signatureLen`, `size_t total`, `size_t received`, `bool activeFlag`, `bool abortFlag`, `unsigned long lastActivity`. Add one `status(const char* fmt, ...)` helper that formats into a static buffer and calls `ctrl->setValue(...)`, so every reply is a single readable string.

Control callback (runs in the BLE host task):
- reject `!connInfo.isBonded() || !connInfo.isEncrypted()` with `status("ERR:AUTH")`;
- `MTU` → `status("MTU:%u", connInfo.getMTU())`;
- `ABORT` → request abort;
- `BEGIN <size> <sha256> <version> <key_id> <b64sig>` → validate field count, size ≤ target partition size, `compareVersion(version, FIRMWARE_VERSION) > 0`, `compareVersion(version, prefs.getString("min_version", "0.0.0")) > 0`, hex-decode the digest, base64-decode the signature (DER length 8–72); then `esp_ota_get_next_update_partition(nullptr)`, `esp_ota_begin(target, size, &handle)`, start the SHA-256 context, hash `version + "\n"`, `status("READY")`;
- `END` → enqueue the partial sector and a finish marker;
- anything else → `status("ERR:BADREQ")`.

Data callback: only while `activeFlag`; take a free 4 KB buffer (blocking at most 2 s), copy bytes, update the SHA-256, and enqueue the sector when full; on queue timeout call `abortWith("BUSY")`.

Writer task: waits on the queue; `esp_ota_write(handle, buf, len)`; `received += len`; `status("RECV:%u", received)`; returns the buffer; on a finish marker: `mbedtls_sha256_finish`, `esp_ota_end`, `mbedtls_pk_parse_public_key(FIRMWARE_PUBLIC_KEY_DER, ...)`, `mbedtls_pk_verify(..., MBEDTLS_MD_SHA256, digest, 32, signature, signatureLen)`, `esp_ota_set_boot_partition(target)`, `status("OK")`, `vTaskDelay(pdMS_TO_TICKS(500))`, `ESP.restart()`. Any failure: `esp_ota_abort(handle)`, free mbedtls contexts, `status("ERR:<CODE>")`, `activeFlag = false`.

`ota::loop()`: while active, abort after 30 s without activity; outside OTA, once `millis() > 3000`, if `esp_ota_get_state_partition(running, &state) == ESP_OK && state == ESP_OTA_IMG_PENDING_VERIFY`, call `esp_ota_mark_app_valid_cancel_rollback()` and write `FIRMWARE_VERSION` to `min_version`.

`extern "C" bool verifyRollbackLater() { return true; }` lives in `ota.cpp`. Include `<esp_ota_ops.h>`, `<mbedtls/pk.h>`, `<mbedtls/sha256.h>`, `<Preferences.h>`, `"firmware_public_key.h"`.

- [ ] **Step 4: Wire it into the sketch**

In `setupBLE()`, after the HID service is created: `NimBLEDevice::setMTU(517);` and `ota::setup(pServer);`. In `loop()` after `handleCmd()`: `ota::loop();`. In `updateLED()`: `if (ota::active()) { digitalWrite(LED_PIN, (millis() / 100) % 2); return; }`.

- [ ] **Step 5: Compile and test**

Run: `arduino-cli compile --fqbn esp32:esp32:esp32c3:CDCOnBoot=cdc .`
Expected: compiles with no errors; `python3 -m pytest tests/test_firmware_ota_source.py -q` passes.

- [ ] **Step 6: Commit**

```bash
git add ota.h ota.cpp octopad.ino tests/test_firmware_ota_source.py
git commit -m "feat(firmware): add signed BLE OTA with rollback"
```

---

### Task 6: Linux BLE OTA transport

**Files:**
- Modify: `linux-app/ble_bridge.py` (characteristic discovery in `_try_connect`, a `_OtaLink` class, `send_firmware`)
- Test: `tests/test_bridge_link.py` (append discovery tests)

**Interfaces:**
- Consumes: `octopad_update.ota.upload`, `OTA_CTRL_UUID`, `OTA_DATA_UUID`.
- Produces: `BleBridge.send_firmware(asset, path, on_progress=None, cancel=None) -> None`.

- [ ] **Step 1: Write the failing discovery test**

```python
# tests/test_bridge_link.py (append)
from ble_bridge import BleBridge

def test_ota_characteristic_paths_are_discovered():
    objects = {
        "/org/bluez/hci0/dev_X/service4": {"org.bluez.GattService1": {"UUID": "6f63746f-7061-4430-8001-000000000004"}},
        "/org/bluez/hci0/dev_X/service4/char4": {"org.bluez.GattCharacteristic1": {
            "UUID": "6f63746f-7061-4430-8001-000000000004", "Service": "/org/bluez/hci0/dev_X/service4"}},
        "/org/bluez/hci0/dev_X/service4/char5": {"org.bluez.GattCharacteristic1": {
            "UUID": "6f63746f-7061-4430-8001-000000000005", "Service": "/org/bluez/hci0/dev_X/service4"}},
    }
    bridge = BleBridge()
    ctrl, data = bridge._find_ota_paths(objects, "/org/bluez/hci0/dev_X")
    assert ctrl.endswith("char4") and data.endswith("char5")
```

- [ ] **Step 2: Run it and watch it fail**

Run: `python3 -m pytest tests/test_bridge_link.py::test_ota_characteristic_paths_are_discovered -q`
Expected: FAIL — `_find_ota_paths` missing.

- [ ] **Step 3: Implement discovery and `_OtaLink`**

`_find_ota_paths(objects, device_path)` returns `(ctrl_path, data_path)` by matching `UUID` on characteristics whose `Service` belongs to `device_path` (return `(None, None)` when missing). In `_try_connect`, store the pair after the RX path. `_OtaLink` implements `write_control`/`write_data` with `_call(path, _GCHAR, "WriteValue", GLib.Variant("(aya{sv})", (list(payload), {})), timeout_ms=15000)` and `read_control` with `ReadValue`, decoding bytes and stripping `\x00` and whitespace. While an upload runs, set `self._ota_active = True` so `send_command` refuses to interleave commands.

`send_firmware` raises `RuntimeError("pad is not connected")` when the bridge is not connected or the paths are missing; otherwise it builds the link and calls `ota.upload`, resetting `_ota_active` in `finally`.

- [ ] **Step 4: Run the tests**

Run: `python3 -m pytest tests/test_bridge_link.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add linux-app/ble_bridge.py tests/test_bridge_link.py
git commit -m "feat(linux): send firmware over the BLE OTA service"
```

---

### Task 7: Windows BLE OTA transport

**Files:**
- Modify: `windows-app/ble_bridge.py` (characteristic lookup, `_OtaLink`, `send_firmware`)
- Test: `tests/test_windows_ble_bridge.py` (append)

**Interfaces:**
- Produces: `BleBridge.send_firmware(asset, path, on_progress=None, cancel=None) -> None`; `_OtaLink` schedules coroutines with `asyncio.run_coroutine_threadsafe(...).result(timeout)` on the bridge loop.

- [ ] **Step 1: Write the failing link test**

```python
# tests/test_windows_ble_bridge.py (append)
import asyncio, threading, pytest

def test_ota_link_round_trips_through_the_client(windows_ble_bridge):
    class Client:
        def __init__(self): self.writes = []
        async def write_gatt_char(self, char, data, response=True):
            self.writes.append((char, bytes(data), response))
        async def read_gatt_char(self, char): return b"READY\x00"
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    client = Client()
    link = windows_ble_bridge._OtaLink(loop, client, "ctrl", "data")
    try:
        link.write_control("MTU")
        link.write_data(b"abc")
        assert link.read_control() == "READY"
    finally:
        loop.call_soon_threadsafe(loop.stop)
        loop.close()
    assert client.writes[0][0] == "ctrl" and client.writes[0][2] is True
    assert client.writes[1] == ("data", b"abc", True)
```

- [ ] **Step 2: Run it and watch it fail**

Run: `python3 -m pytest tests/test_windows_ble_bridge.py::test_ota_link_round_trips_through_the_client -q`
Expected: FAIL — `_OtaLink` missing.

- [ ] **Step 3: Implement `_OtaLink` and `send_firmware`**

`_OtaLink.__init__(loop, client, ctrl_uuid, data_uuid)`; methods call `asyncio.run_coroutine_threadsafe(self._write(...), self._loop).result(20)`; `read_control` decodes bytes and strips `\x00`/whitespace. `send_firmware` raises when `self._client is None` or the UUIDs are missing from `client.services`, then runs `ota.upload` in the calling thread (the controller's worker) and resets `_ota_active` in `finally`. Discover the two characteristics with a `_find_ota_characteristics(client)` helper returning `(ctrl, data)`.

- [ ] **Step 4: Run the tests**

Run: `python3 -m pytest tests/test_windows_ble_bridge.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add windows-app/ble_bridge.py tests/test_windows_ble_bridge.py
git commit -m "feat(windows): send firmware over the BLE OTA service"
```

---

### Task 8: Update controller

**Files:**
- Create: `octopad_update/controller.py`
- Test: `tests/test_controller.py`

**Interfaces:**
- Produces: `UpdateController(*, platform, current_version, on_state, state_path, install_app=None, ble_ota=None, usb_flash=None, pad_version_getter=None, feed_loader=feed.load_manifest, downloader=download.download_verified, check_interval_s=86400, quit=None)` with `start()`, `check(manual=False)`, `install_app()`, `install_firmware(transport="ble")`, `cancel()`, and attributes `manifest` and `phase`.
- `on_state` is called from worker threads with keyword arguments `phase`, `message`, `progress`, `app_version`, `firmware_version`, `notes_url`.
- `ble_ota(asset, path, on_progress, cancel)`, `usb_flash(path, on_progress, cancel)`, `install_app(path)`, `pad_version_getter() -> str | None`, `quit()`.

- [ ] **Step 1: Write the failing controller tests**

```python
# tests/test_controller.py
import pytest
from octopad_update.controller import UpdateController
from octopad_update.manifest import Asset, FirmwareAsset, Manifest

def _manifest(version="2.9.0", fw="2.9.0"):
    return Manifest(key_id="app-2026", schema=1, channel="stable", version=version,
                    released="2026-12-20T10:00:00Z", notes_url="https://x/notes",
                    app={"linux": Asset("https://x/a.deb", "a" * 64, 10),
                         "windows": Asset("https://x/a.exe", "b" * 64, 10)},
                    firmware=FirmwareAsset("https://x/f.bin", "c" * 64, 10, fw, "2.9.0",
                                           "fw-2026", b"sig"))

def _make(tmp_path, manifest=None, **overrides):
    events = []
    kwargs = dict(platform="linux", current_version="2.8.0",
                  on_state=lambda **kw: events.append(kw), state_path=str(tmp_path / "u.json"),
                  feed_loader=lambda: manifest or _manifest(),
                  quit=lambda: None)
    kwargs.update(overrides)
    # downloader(url, sha256=..., size=..., dest_dir=..., on_progress=..., cancel=...)
    kwargs.setdefault("downloader",
                      lambda url, sha256, size, **kw: "/tmp/verified")
    return UpdateController(**kwargs), events

def test_reports_available_versions(tmp_path):
    controller, events = _make(tmp_path)
    controller.check()
    assert events[-1]["phase"] == "available"
    assert events[-1]["app_version"] == "2.9.0"
    assert events[-1]["firmware_version"] == "2.9.0"

def test_no_update_for_the_same_version(tmp_path):
    controller, events = _make(tmp_path, manifest=_manifest(version="2.8.0", fw="2.8.0"),
                               current_version="2.8.0")
    controller.check()
    assert events[-1]["phase"] == "idle"

def test_dev_build_never_checks(tmp_path, monkeypatch):
    controller, events = _make(tmp_path, current_version="2.8.0-0.dev.20261212.gabc1234")
    controller.check(manual=True)
    assert events == [] or events[-1]["phase"] == "dev"

def test_install_app_uses_the_verified_path(tmp_path):
    calls = []
    controller, events = _make(tmp_path, install_app=lambda path: calls.append(path))
    controller.check(); controller.install_app()
    assert calls == ["/tmp/verified"]
    assert events[-1]["phase"] == "done"

def test_firmware_waits_for_the_new_hello(tmp_path):
    sent, versions = [], iter(["2.8.0", "2.8.0", "2.9.0"])
    controller, events = _make(
        tmp_path,
        pad_version_getter=lambda: next(versions),
        ble_ota=lambda asset, path, progress, cancel: sent.append(asset.version))
    controller.check(); controller.install_firmware("ble")
    assert sent == ["2.9.0"]
    assert events[-1]["phase"] == "done"

def test_error_phase_on_feed_failure(tmp_path):
    def boom(): raise RuntimeError("offline")
    controller, events = _make(tmp_path, feed_loader=boom)
    controller.check()
    assert events[-1]["phase"] == "error"
```

- [ ] **Step 2: Run it and watch it fail**

Run: `python3 -m pytest tests/test_controller.py -q`
Expected: FAIL — no module `octopad_update.controller`.

- [ ] **Step 3: Implement `controller.py`**

- Persist `{"last_check": <epoch>}` in `state_path`; `start()` checks only when `time.time() - last_check >= check_interval_s`.
- `check()` refuses when `semver.is_dev(current_version)`, emitting `dev` once.
- Download flow: `install_app()` needs a manifest and `install_app` callback; downloads `manifest.app[platform]` with a cancel event and `on_progress` mapped to `0.0–0.5`, emits `installing`, calls the callback, emits `done`, then `quit()`.
- `install_firmware(transport)` re-checks `semver.is_newer(asset.version, pad_version_getter())`, refuses when `semver.is_newer(asset.min_app, current_version)`, downloads to 0.0–0.3, then calls `ble_ota`/`usb_flash` with progress 0.3–1.0, then polls `pad_version_getter()` every second for 90 s until it equals `asset.version`; mismatch → `error` with "pad did not report the new version".
- Every exception becomes `phase="error"` with `str(exc)`; never let a worker exception escape.
- `cancel()` sets the shared `threading.Event`; downloads raise `DownloadCancelled`, uploads raise `OtaCancelled`; both map to `phase="idle", message="Update cancelled"`.
- Store the injected callbacks as private attributes (`self._install_app`, `self._ble_ota`, `self._usb_flash`): `install_app` is also a method name, so a public attribute would shadow it.

- [ ] **Step 4: Run the tests**

Run: `python3 -m pytest tests/test_controller.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add octopad_update/controller.py tests/test_controller.py
git commit -m "feat(update): add the shared update controller"
```

---

### Task 9: USB recovery flash

**Files:**
- Create: `linux-app/updater.py`, `windows-app/updater.py` (flash functions only in this task; install functions arrive in Tasks 10–11)
- Test: `tests/test_usb_flash.py`, `tests/test_windows_updater.py`

**Interfaces:**
- Produces (both modules): `UpdaterError`, `esptool_path() -> str`, `flash_usb(image_path, on_progress=None, cancel=None, port=None) -> None`.
- `flash_usb` calls `state.disconnect_serial()` first and `state.reconnect_serial()` in `finally`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_usb_flash.py
import pytest
import updater

def test_esptool_argv_targets_the_app_partition(monkeypatch, tmp_path):
    calls, progress = [], []
    ok = type("R", (), {"returncode": 0, "stderr": ""})()
    monkeypatch.setattr(updater, "esptool_path", lambda: "/usr/bin/esptool")
    monkeypatch.setattr(updater.subprocess, "run", lambda argv, **kw: (calls.append(argv), ok)[1])
    monkeypatch.setattr(updater.state, "disconnect_serial", lambda: calls.append("release"))
    monkeypatch.setattr(updater.state, "reconnect_serial", lambda: calls.append("reconnect"))
    image = tmp_path / "fw.bin"; image.write_bytes(b"x")
    updater.flash_usb(str(image), port="/dev/ttyACM0", on_progress=progress.append)
    assert calls[0] == "release" and calls[-1] == "reconnect"
    argv = calls[1]
    assert argv[:6] == ["/usr/bin/esptool", "--chip", "esp32c3", "--port", "/dev/ttyACM0"]
    assert argv[-3:] == ["write_flash", "0x10000", str(image)]
    assert progress[0] == 0.0 and progress[-1] == 1.0

def test_requires_a_port(monkeypatch):
    monkeypatch.setattr(updater.state, "serial_port", None)
    with pytest.raises(updater.UpdaterError):
        updater.flash_usb("fw.bin")
```

- [ ] **Step 2: Run it and watch it fail**

Run: `python3 -m pytest tests/test_usb_flash.py -q`
Expected: FAIL — no module `updater`.

- [ ] **Step 3: Implement both adapters**

Both modules use `shutil.which("esptool") or shutil.which("esptool.py")` and raise `UpdaterError("esptool is not installed")` when absent. `flash_usb` picks `port or state.serial_port`, raises `UpdaterError("connect the pad with a USB cable")` when neither exists, emits `0.0`, releases serial, runs the argv list with `subprocess.run(..., capture_output=True, text=True)` and `check=False`, raises `UpdaterError` with the last 400 characters of stderr on a non-zero exit, emits `1.0`, and always reconnects. Honour `cancel` between phases (esptool itself cannot be interrupted cleanly; cancel before starting only).

Windows test mirrors the Linux one by loading `windows-app/updater.py` with `conftest._load_from_path("win_updater", ...)` and monkeypatching its `state`, `subprocess` and `esptool_path`.

- [ ] **Step 4: Run the tests**

Run: `python3 -m pytest tests/test_usb_flash.py tests/test_windows_updater.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add linux-app/updater.py windows-app/updater.py tests/test_usb_flash.py tests/test_windows_updater.py
git commit -m "feat(update): flash firmware over USB from the app"
```

---

### Task 10: Linux app install path

**Files:**
- Modify: `linux-app/updater.py` (append `install_mode`, `install_app`, `relaunch`), `packaging/deb/build_deb.sh` (copy `octopad_update`, dependencies)
- Test: `tests/test_linux_updater.py`

**Interfaces:**
- Produces: `install_mode() -> "deb" | "source"`, `install_app(path: str) -> None`, `relaunch() -> None`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_linux_updater.py
import pytest
import updater

def test_install_mode_detects_the_deb(monkeypatch):
    monkeypatch.setattr(updater.os.path, "realpath", lambda p: "/usr/lib/octopad/updater.py")
    assert updater.install_mode() == "deb"
    monkeypatch.setattr(updater.os.path, "realpath", lambda p: "/home/u/octopad/linux-app/updater.py")
    assert updater.install_mode() == "source"

def test_install_app_runs_pkexec_apt_get(monkeypatch):
    calls = []
    ok = type("R", (), {"returncode": 0, "stderr": ""})()
    monkeypatch.setattr(updater.subprocess, "run", lambda argv, **kw: (calls.append(argv), ok)[1])
    monkeypatch.setattr(updater, "relaunch", lambda: calls.append("relaunch"))
    updater.install_app("/tmp/octopad_2.9.0_all.deb")
    assert calls == [["pkexec", "apt-get", "install", "-y", "/tmp/octopad_2.9.0_all.deb"],
                     "relaunch"]
```

- [ ] **Step 2: Run it and watch it fail**

Run: `python3 -m pytest tests/test_linux_updater.py -q`
Expected: FAIL — `install_mode` missing.

- [ ] **Step 3: Implement the adapter**

`install_mode` returns `"deb"` when `os.path.realpath(__file__)` is under `/usr/lib/octopad/`; otherwise `"source"`. `install_app` runs the argv list with `capture_output=True`, `text=True`, `check=False`, raises `UpdaterError` with apt's last stderr lines on failure, and calls `relaunch()` only after a successful install. `relaunch` spawns `["/bin/sh", "-c", "sleep 1; exec /usr/bin/octopad"]` with `start_new_session=True`, `stdin`/`stdout`/`stderr` to `DEVNULL`, swallowing `OSError`.

- [ ] **Step 4: Update the Debian package**

In `build_deb.sh`: after `cp -a "$APP_SRC/." "$LIB/"`, add `cp -a "$REPO_ROOT/octopad_update" "$LIB/octopad_update"` and purge its `__pycache__` in the existing `find`. Add to `Depends:` `python3-cryptography, esptool, pkexec | policykit-1`.

- [ ] **Step 5: Verify the package builds and ships the package**

Run:

```bash
out=$(mktemp -d) && ./packaging/deb/build_deb.sh 2.9.0 "$out" && \
dpkg-deb --contents "$out"/*.deb | grep -E 'octopad_update/(controller|manifest)\.py' && \
dpkg-deb --field "$out"/*.deb Depends
```

Expected: both files listed and `Depends` contains `python3-cryptography, esptool`.

- [ ] **Step 6: Run the tests**

Run: `python3 -m pytest tests/test_linux_updater.py -q`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add linux-app/updater.py packaging/deb/build_deb.sh tests/test_linux_updater.py
git commit -m "feat(linux): install signed .deb updates from the app"
```

---

### Task 11: Windows installer and install path

**Files:**
- Create: `packaging/windows/octopad.iss`
- Modify: `windows-app/updater.py` (append `install_mode`, `install_app`), `windows-app/octopad.spec`, `windows-app/requirements.txt`, `.github/workflows/build.yml` (Windows job)
- Test: `tests/test_windows_updater.py`

**Interfaces:**
- Produces: `install_mode() -> "installed" | "portable"`, `install_app(path: str) -> None`; reads `HKCU\Software\OctoPad\InstallDir` via `winreg`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_windows_updater.py (append)
import os, sys
from conftest import _load_from_path, WINDOWS_APP

def _win_updater():
    return _load_from_path("win_updater_mod", os.path.join(WINDOWS_APP, "updater.py"))

def test_silent_install_flags(monkeypatch):
    mod = _win_updater()
    calls = []
    monkeypatch.setattr(mod.subprocess, "Popen", lambda argv, **kw: calls.append(argv))
    mod.install_app(r"C:\tmp\OctoPad-Setup-2.9.0.exe")
    assert calls == [[r"C:\tmp\OctoPad-Setup-2.9.0.exe",
                      "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"]]

def test_portable_without_registry(monkeypatch):
    mod = _win_updater()
    monkeypatch.setattr(mod, "_install_dir", lambda: None)
    assert mod.install_mode() == "portable"
```

- [ ] **Step 2: Run it and watch it fail**

Run: `python3 -m pytest tests/test_windows_updater.py -q`
Expected: FAIL — `install_mode` missing.

- [ ] **Step 3: Implement the Windows adapter**

`_install_dir()` opens `winreg.HKEY_CURRENT_USER`, `Software\OctoPad`, value `InstallDir`; returns `None` on `FileNotFoundError`/`OSError` (and on non-Windows). `install_mode` returns `"installed"` when the directory contains `OctoPad.exe`. `install_app` spawns the installer with the flags above (`close_fds=True`) and returns; the controller then calls `quit()`, which exits the app so the installer can replace the exe, and the installer relaunches it.

- [ ] **Step 4: Write the Inno Setup script**

`packaging/windows/octopad.iss` with `PrivilegesRequired=lowest`, `DefaultDirName={localappdata}\Programs\OctoPad`, `OutputBaseFilename=OctoPad-Setup-{#MyVersion}`, `ArchitecturesInstallIn64BitMode=x64compatible`, `CloseApplications=yes`, `RestartApplications=no`, `SetupIconFile=..\..\windows-app\octopad.ico`, `[Files] Source: "..\..\dist\OctoPad.exe"; DestDir: "{app}"`, `[Icons]` Start Menu + optional autostart task, `[Registry] HKCU\Software\OctoPad\InstallDir` (string, `{app}`), `[Run] Filename: "{app}\OctoPad.exe"; Flags: nowait`. `{#MyVersion}` comes from `/DMyVersion=<version>` passed to `iscc`.

- [ ] **Step 5: Update the Windows build**

`requirements.txt`: add `cryptography>=41` and `esptool>=4.7`. `octopad.spec`: `pathex=[os.path.join(SPECPATH, "..")]`, add `"octopad_update", "octopad_update.controller", "octopad_update.feed", "octopad_update.manifest", "octopad_update.ota", "octopad_update.semver"` to `hiddenimports`, and set `upx=False`. In `build.yml`'s `build-exe` job add `choco install innosetup --no-progress -y` and, after the PyInstaller step:

```powershell
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DMyVersion="${{ needs.version.outputs.asset }}" packaging\windows\octopad.iss
Copy-Item "packaging\windows\Output\OctoPad-Setup-${{ needs.version.outputs.asset }}.exe" "dist\octopad_${{ needs.version.outputs.asset }}_windows-x64-setup.exe"
```

Upload both the portable exe and the setup exe.

- [ ] **Step 6: Run the tests and the Windows smoke test**

Run: `python3 -m pytest tests/test_windows_updater.py -q && python3 scripts/smoke_windows.py`
Expected: PASS and the smoke test exits 0.

- [ ] **Step 7: Commit**

```bash
git add packaging/windows/octopad.iss windows-app/updater.py windows-app/octopad.spec windows-app/requirements.txt .github/workflows/build.yml tests/test_windows_updater.py
git commit -m "feat(windows): install signed per-user updates"
```

---

### Task 12: Updates page and startup wiring

**Files:**
- Modify: `linux-app/state.py`, `windows-app/state.py` (update state + setter), `linux-app/ui/window.py`, `windows-app/ui/window.py` (`_PAGES`, `_get_page`, toast handling), `linux-app/main.py`, `windows-app/main.py` (controller construction), `windows-app/octopad.spec` (page module)
- Create: `linux-app/ui/updates_page.py`, `windows-app/ui/updates_page.py`
- Test: `tests/test_state_updates.py`

**Interfaces:**
- Produces (both `state` modules): fields `update_phase`, `update_message`, `update_progress`, `update_app_version`, `update_firmware_version`, `update_notes_url`; `set_update_state(phase, message="", progress=0.0, app_version=None, firmware_version=None, notes_url=None)` emitting `update-changed` with those values.

- [ ] **Step 1: Write the failing state test**

```python
# tests/test_state_updates.py
import state

def test_update_state_emits_the_new_values():
    seen = []
    unsubscribe = state.subscribe(lambda event, **data: seen.append((event, data)))
    try:
        state.set_update_state("available", "Update ready", 0.0,
                               app_version="2.9.0", firmware_version="2.9.0",
                               notes_url="https://x/notes")
    finally:
        unsubscribe()
    event, data = seen[-1]
    assert event == "update-changed"
    assert data["app_version"] == "2.9.0"
    assert state.update_phase == "available"
```

- [ ] **Step 2: Run it and watch it fail**

Run: `python3 -m pytest tests/test_state_updates.py -q`
Expected: FAIL — `set_update_state` missing.

- [ ] **Step 3: Add the state fields and page**

Implement the setter in both apps exactly as declared (emit only when something changed, like the neighbouring setters). Build `UpdatesPage` with: a "Application" group showing current and latest version, an "Update app" button, a "Firmware" group showing the pad's `HELLO` version and the latest, "Update firmware" (BLE) and "Update via USB" buttons, a "Check now" button, a progress bar, a status label, and a release-notes link. Disable app update with "This copy updates via git" when `install_mode()` is `"source"`/`"portable"`. Disable firmware buttons while `state.firmware_version is None`. Subscribe to `update-changed` and re-render; unsubscribe on destroy.

- [ ] **Step 4: Register the page and the controller**

Add `("updates", "Updates", "software-update-available-symbolic")` to `_PAGES` and a branch in `_get_page` (both apps; Windows label only). In `main.py`, after the BLE bridge is created:

```python
from octopad_update.controller import UpdateController
import updater

self.updater = UpdateController(
    platform="linux",                      # "windows" in the Windows app
    current_version=version_module.app_version(),
    on_state=lambda **kw: state.set_update_state(**kw),
    state_path=os.path.join(config_dir, "update.json"),   # ~/.config/octopad or %APPDATA%\OctoPad
    install_app=updater.install_app if updater.install_mode() == "deb" else None,  # "installed"
    ble_ota=self.ble.send_firmware if self.ble is not None else None,
    usb_flash=updater.flash_usb,
    pad_version_getter=lambda: state.firmware_version,
    quit=self._request_quit)
self.updater.start()
```

`self.ble` is created before the window in both apps, so the controller can be built there; `state` is the module-level import in each `main.py`.

Linux `install_app` here is only a marker; the controller calls it with the verified path, so the adapter must also `relaunch()` after a successful install (do that inside `updater.install_app`).

- [ ] **Step 5: Show one toast**

In each window's state handler: on `update-changed` with `phase == "available"` and a version not yet announced, call `show_toast(f"OctoPad {app_version} is available", "info")` and remember the version.

- [ ] **Step 6: Run the checks**

Run: `python3 -m pytest tests/test_state_updates.py -q && python3 scripts/smoke_windows.py && scripts/check.sh --no-firmware`
Expected: PASS, smoke exits 0, pyflakes clean.

- [ ] **Step 7: Commit**

```bash
git add linux-app/state.py windows-app/state.py linux-app/ui/updates_page.py windows-app/ui/updates_page.py \
        linux-app/ui/window.py windows-app/ui/window.py linux-app/main.py windows-app/main.py \
        windows-app/octopad.spec tests/test_state_updates.py
git commit -m "feat(ui): add the Updates page to both apps"
```

---

### Task 13: Release manifest builder

**Files:**
- Create: `scripts/release_manifest.py`
- Test: `tests/test_release_manifest.py`

**Interfaces:**
- Produces: `python3 scripts/release_manifest.py --version V --tag vV --base-url URL --linux PATH --windows PATH --firmware PATH --app-key PEM --firmware-key PEM --out DIR` writes `DIR/latest.json` and `DIR/latest.json.sig`; `--verify DIR` re-parses them with the committed public keys.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_release_manifest.py
import os, subprocess, sys
from cryptography.hazmat.primitives import serialization
from octopad_update import manifest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "release_manifest.py")

def test_builds_a_verifiable_manifest(tmp_path):
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "gen_signing_keys.py"),
                    "--out", str(tmp_path / "keys"), "app-2026", "fw-2026"], check=True)
    app_pem = tmp_path / "keys" / "app-2026.key.pem"
    fw_pem = tmp_path / "keys" / "fw-2026.key.pem"
    for name in ("linux.deb", "windows.exe", "firmware.bin"):
        (tmp_path / name).write_bytes(b"payload-" + name.encode())
    subprocess.run([sys.executable, SCRIPT, "--version", "2.9.0", "--tag", "v2.9.0",
                    "--base-url", "https://github.com/x/y/releases/download/v2.9.0",
                    "--linux", str(tmp_path / "linux.deb"),
                    "--windows", str(tmp_path / "windows.exe"),
                    "--firmware", str(tmp_path / "firmware.bin"),
                    "--app-key", str(app_pem), "--firmware-key", str(fw_pem),
                    "--out", str(tmp_path / "out")], check=True)
    body = (tmp_path / "out" / "latest.json").read_bytes()
    sig = (tmp_path / "out" / "latest.json.sig").read_bytes()
    app_pub = serialization.load_pem_private_key(app_pem.read_bytes(), None).public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    m = manifest.parse(body, sig, {"app-2026": app_pub})
    assert m.version == "2.9.0"
    assert m.firmware.version == "2.9.0"
    assert m.app["linux"].size == len(b"payload-linux.deb")
```

- [ ] **Step 2: Run it and watch it fail**

Run: `python3 -m pytest tests/test_release_manifest.py -q`
Expected: FAIL — script missing.

- [ ] **Step 3: Implement the builder**

Read each asset, compute SHA-256 and size, build the JSON in a stable key order, dump with `sort_keys=True, separators=(",", ":")` plus a trailing newline, sign the exact bytes with the app key, and write `<dir>/latest.json.sig`. The firmware signature is over `version + "\n" + image` and is base64 DER in `firmware.signature`. `key_id` values come from `--app-key-id` (default `app-2026`) and `--firmware-key-id` (default `fw-2026`). Reject a missing/short asset and a firmware version that differs from `--version`. `--verify DIR` parses with `APP_PUBLIC_KEYS` and exits 1 on any error.

- [ ] **Step 4: Run the tests**

Run: `python3 -m pytest tests/test_release_manifest.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/release_manifest.py tests/test_release_manifest.py
git commit -m "feat(release): build and sign the update manifest"
```

---

### Task 14: Signed stable release job

**Files:**
- Modify: `.github/workflows/build.yml` (`release` job: draft → assets → manifest → publish; `build-exe` artifact upload)
- Test: YAML parse check

**Interfaces:**
- Consumes: `scripts/release_manifest.py`, secrets `APP_SIGNING_KEY`, `FIRMWARE_SIGNING_KEY`, environment `release`.

- [ ] **Step 1: Rewrite the `release` job**

The job keeps `if: startsWith(github.ref, 'refs/tags/v')`, adds `needs: [checks, version, build-deb, build-exe, build-firmware]`, `environment: release`, and `permissions: contents: write`. Steps: checkout with tags; download artifacts; `sha256sum octopad_* > SHA256SUMS.txt`; `python -m pip install cryptography`; create the draft:

```bash
gh release create "$TAG" --draft --title "OctoPad $TAG" --generate-notes
gh release upload "$TAG" dist/*.deb dist/*.exe dist/*firmware.bin dist/SHA256SUMS.txt
```

Then write the keys and build the manifest:

```bash
umask 077
printf '%s\n' "$APP_SIGNING_KEY" > "$RUNNER_TEMP/app.pem"
printf '%s\n' "$FIRMWARE_SIGNING_KEY" > "$RUNNER_TEMP/fw.pem"
python3 scripts/release_manifest.py --version "$VERSION" --tag "$TAG" \
  --base-url "https://github.com/$GITHUB_REPOSITORY/releases/download/$TAG" \
  --linux "$(ls dist/*_all.deb)" --windows "$(ls dist/*windows-x64-setup.exe)" \
  --firmware "$(ls dist/*_firmware.bin)" \
  --app-key "$RUNNER_TEMP/app.pem" --firmware-key "$RUNNER_TEMP/fw.pem" --out dist
python3 scripts/release_manifest.py --verify dist
```

Upload `latest.json` and `latest.json.sig`, assert the version equals `VERSION`, then publish with `gh release edit "$TAG" --draft=false`. Finish with the existing published-asset-name comparison, now including the two manifest files.

- [ ] **Step 2: Guard the version**

Before creating the draft, fail when `cat VERSION` != `${TAG#v}` (the snapshot job already uses the stamped VERSION).

- [ ] **Step 3: Verify the YAML parses**

Run: `python3 -c "import yaml,glob; [yaml.safe_load(open(p)) for p in glob.glob('.github/**/*.yml', recursive=True)]; print('ok')"`
Expected: `ok`.

- [ ] **Step 4: Commit**

```bash
git add .github/workflows/build.yml
git commit -m "ci: publish drafted, signed update manifests"
```

---

### Task 15: Documentation and release runbook

**Files:**
- Create: `docs/RELEASING.md`
- Modify: `README.md`, `SECURITY.md`, `CHANGELOG.md`, `CONTRIBUTING.md`

**Interfaces:** none (documentation).

- [ ] **Step 1: Write the runbook**

`docs/RELEASING.md` covers: generating keys (Task 2 commands), storing the two PEMs as secrets in the protected `release` environment, adding required reviewers and the tag ruleset, bumping `VERSION` with `scripts/set_version.py`, updating `CHANGELOG.md`, tagging `vX.Y.Z`, what the pipeline publishes (order and manifest), verifying a release manually (`scripts/release_manifest.py --verify`, `sha256sum -c`), rotating a key (new app key shipped in the previous release; firmware key rotation via a firmware signed by the old key), and recovery if a release was published with a wrong asset (publish a new patch; never edit a published release).

- [ ] **Step 2: Document the hardware checklist**

Append to `docs/RELEASING.md` a checklist to run before tagging anything that touches the firmware or updater:

```markdown
- [ ] 2.8.0 pad flashed to the new firmware over USB; keymap, name, timings and bond intact.
- [ ] Second update over BLE: progress shown, pad reboots, `HELLO` reports the new version.
- [ ] Tampered firmware (one byte flipped) → `ERR:SIG`, pad still runs the old firmware.
- [ ] Cancel mid-transfer → `ABORTED`, pad still works.
- [ ] Power removed at 50% → pad boots the old firmware.
- [ ] Older version pushed → `ERR:VERSION`.
- [ ] BLE HID keeps typing during the transfer.
- [ ] Bond removed → OTA characteristics refuse the write.
- [ ] Same checklist on Windows (`bleak`) and Linux (BlueZ).
```

- [ ] **Step 3: Update the user-facing docs**

`README.md`: install from the setup installer / `.deb`, then "Updates happen from Settings → Updates". `SECURITY.md`: the trust model (two keys, ECDSA P-256, firmware verifies before committing, no secure boot), how to report a lost key. `CHANGELOG.md`: next version entry. `CONTRIBUTING.md`: "change VERSION with `scripts/set_version.py`, never by hand".

- [ ] **Step 4: Run the full local check**

Run: `scripts/check.sh --firmware`
Expected: pyflakes clean, pytest passes, firmware compiles, "All checks passed".

- [ ] **Step 5: Commit**

```bash
git add docs/RELEASING.md README.md SECURITY.md CHANGELOG.md CONTRIBUTING.md
git commit -m "docs: document release signing and the update flow"
```

---

## Execution notes

- Tasks 1–4, 8, 10–15 are fully testable in CI. Tasks 5–7, 9 need real hardware for their acceptance criteria, but compile, lint and unit tests gate them here; the hardware checklist in Task 15 is the release gate.
- The private keys generated in Task 2 exist only in `~/.config/octopad/keys/` on this machine until the owner copies them into GitHub secrets. Losing them means shipping a firmware/app update signed by the old key is impossible; treat that directory as production material.
- `latest.json` is published only from stable tags. Snapshot builds keep working exactly as today.
- After Task 15, run the hardware checklist on one pad of each firmware generation (2.8.0 and new) before announcing the release.
