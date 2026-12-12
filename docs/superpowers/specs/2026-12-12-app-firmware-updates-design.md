# App and firmware updates — design

**Date:** 2026-12-12
**Status:** approved

## Intent

Ship OctoPad as a public open-source product that updates itself: the desktop
app tells the user when a newer stable release exists and installs it from
inside the app, and the firmware updates wirelessly over Bluetooth from the
same app. Users no longer download packages by hand, and a failed update must
never leave them with a bricked pad or a lost keymap.

## Today

- `build.yml` already publishes a `.deb`, a Windows onefile `.exe`, the
  firmware `.bin` and `SHA256SUMS.txt` on every stable tag, plus a moving
  `snapshot` prerelease for every push to `main`.
- `VERSION` is the single product version; both apps read it at runtime and
  the firmware reports it in `HELLO:OCTOPAD:<name>:v<version>`.
- There is no update client, no update manifest and no release signature.
- The firmware has no OTA code and no WiFi. The desktop app holds the USB
  serial port and offers a manual "Release USB for flashing" action.
- The current build already uses the core's default partition table, which
  contains `otadata`, `app0` and `app1` (1.25 MB each) — OTA slots exist today.
  The 640 KB app fits twice.
- The prebuilt arduino-esp32 3.3.5 bootloader is compiled with
  `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=1`; the core exposes weak
  `verifyOta()` / `verifyRollbackLater()` hooks in `initArduino()`.
- The current `build/octopad.ino.merged.bin` is padded to 4 MB. Flashing it
  would overwrite NVS, so merged images are not used for updates.

## Approaches considered

### Firmware

1. **BLE OTA over the existing Bluetooth link (chosen).** The pad is already
   paired with each host; a small OTA GATT service writes the inactive app
   slot, verifies the image, then switches the boot partition.
2. **WiFi OTA.** Faster, but needs SSID/password provisioning, a WiFi stack
   and WiFi/BLE coexistence on the ESP32-C3. Rejected: extra failure modes on
   a device with no display.
3. **Hybrid BLE-triggered access point.** No stored credentials, but the
   desktop app must switch its own network connection. Rejected: poor UX and
   platform-specific.

### App

1. **Signed manifest plus an in-app updater (chosen).** A static
   `latest.json` attached to each stable release, signed with a release key,
   with per-asset SHA-256. The app verifies, downloads, installs and restarts.
2. **OS package managers only** (apt repository + winget). Correct for the OS,
   but does not meet "press Update in the app".
3. **Download release assets and replace files.** Cheapest, but needs root on
   Linux and cannot safely replace a running onefile `.exe` on Windows.

A signed apt repository is deliberately deferred to phase 2. Version 1
installs a verified `.deb` directly, which satisfies the in-app update
requirement without a second publishing pipeline or automatic unattended
upgrades.

## Decisions

### Update feed

- Stable releases attach `latest.json` and `latest.json.sig`. The app fetches
  `https://github.com/SamVivan1/octopad/releases/latest/download/latest.json`.
- Snapshot builds have no feed and development builds (`-0.dev`) do not offer
  updates. Only the stable channel exists in the UI; the schema carries a
  `channel` field for a future beta channel.
- No GitHub API calls in the app (no 60-requests-per-hour/IP limit).
- Check once at startup and at most once per 24 hours, with jitter, off the UI
  thread and offline-safe.

### Manifest and signatures

Manifest schema 1:

```json
{
  "schema": 1,
  "channel": "stable",
  "key_id": "app-2026",
  "version": "2.9.0",
  "released": "2026-12-20T10:00:00Z",
  "notes_url": "https://github.com/SamVivan1/octopad/releases/tag/v2.9.0",
  "app": {
    "linux":   {"url": "...", "sha256": "...", "size": 123},
    "windows": {"url": "...", "sha256": "...", "size": 123}
  },
  "firmware": {
    "version": "2.9.0",
    "min_app": "2.9.0",
    "url": "...",
    "sha256": "...",
    "size": 123,
    "key_id": "fw-2026",
    "signature": "<base64 DER>"
  }
}
```

- Signatures are **ECDSA P-256 with SHA-256, DER encoded**. OpenSSL,
  Python `cryptography` and mbedtls all consume DER, so no conversion exists
  anywhere in the chain.
- `latest.json.sig` signs the exact published bytes of `latest.json`.
- `firmware.signature` signs the **version string and the firmware bytes**:
  the signed payload is `version + "\n" + firmware.bin`. This binds the
  version to the image, so a replayed older image cannot claim a newer
  version. The pad hashes the version line first, then the image chunks, and
  verifies the digest with mbedtls.
- Two keys with separate blast radii: `app-signing` signs manifests,
  `firmware-signing` signs firmware. The firmware embeds only the firmware
  public key.
- Keys carry a `key_id`; the app embeds the current and next app key, the
  firmware embeds one firmware key. Firmware key rotation is a new firmware
  signed with the old key that embeds the new key.
- The private keys live in CI secrets injected into a protected environment
  with manual approval; public keys are committed. Tag pushes and workflow
  changes are protected by repository rulesets.
- Publish order: draft release → upload every asset → upload manifest and
  signature → publish. A published release is never mutated.

### App update — Linux

- Only the `.deb` install path self-updates (detected by the application
  living under `/usr/lib/octopad`). A git-checkout install shows a
  development notice and disables app self-update; firmware updates still work.
- Download into `tempfile.mkdtemp()` with mode 0700, verify SHA-256 immediately
  before install, then run an argv array (no shell):
  `pkexec apt-get install -y /path/file.deb`.
- After success the app spawns a delayed relaunch and exits. A cancelled
  polkit prompt leaves the downloaded file in place for a retry.
- `.deb` dependencies grow by `python3-cryptography` and `esptool`.

### App update — Windows

- Public distribution moves to a **per-user Inno Setup installer** under
  `%LOCALAPPDATA%\Programs\OctoPad`, so updates do not need UAC.
- PyInstaller UPX compression is turned off to reduce antivirus false
  positives.
- The updater downloads the installer, verifies hash and signature, then runs
  it silently and exits. The installer's own `[Run]` entry starts the new
  version, so no external helper process is needed.
- Authenticode signing through SignPath Foundation is pursued when accepted;
  it is not a gate. Manifest and hash verification remain mandatory either
  way, and the SmartScreen warning on first install is documented.
- The existing portable `.exe` stays as an artifact with manual updates; its
  users get a one-time "install for this user" migration prompt.

### Firmware OTA

- No partition-scheme change. A one-time USB flash writes the new app image at
  `0x10000`; bootloader, partition table and NVS (including keymaps and bonds)
  are untouched.
- A small OTA GATT service is added to the existing NimBLE server:
  - control characteristic `...0004` (write + read): `MTU`, `BEGIN <size>
    <sha256> <version> <key_id> <sig>`, `END`, `ABORT`; the device writes the
    matching status into the readable value: `MTU:<n>`, `READY`, `RECV:<n>`,
    `OK`, `ERR:<code>`, `ABORTED`;
  - data characteristic `...0005` (write with response): MTU-sized chunks.
- The app asks the pad for its negotiated MTU (`MTU` → `MTU:<n>`) and sends
  `n - 3` byte chunks, so one code path works on BlueZ and bleak.
- Chunks are accumulated in 4 KB sectors and written by a dedicated FreeRTOS
  task, never inside the GATT callback. A bounded queue plus write-with-response
  provides backpressure.
- Device flow: reject at `BEGIN` any version not newer than the running one and
  the highest accepted version stored in NVS → `esp_ota_begin` → hash
  `version + "\n"` → write chunks → `esp_ota_end` → verify the ECDSA signature
  over the streamed SHA-256 → `esp_ota_set_boot_partition` → restart. Any
  failure before commit calls `esp_ota_abort`; the old firmware keeps booting.
- The prebuilt core's `esp_app_desc_t.version` is the core's build identity
  (`arduino-lib-builder`), not our version, so it is not used. The version
  travels inside the signed OTA payload instead.
- Runtime rollback: the sketch overrides `verifyRollbackLater()` to return
  true and calls `esp_ota_mark_app_valid_cancel_rollback()` only after BLE HID
  and `HELLO` are up. A firmware that crashes before that point is reverted by
  the bootloader.
- OTA characteristics require an encrypted, bonded link (`WRITE_ENC` /
  `READ_ENC` plus an `isBonded()` check). Just Works pairing is retained. A
  physical attacker can still read NVS or flash unsigned code; secure boot and
  flash encryption are documented as out of scope.
- USB recovery uses `esptool` from inside the app: close the serial port,
  write the image at `0x10000`, reconnect. This is also the one-time migration
  path for firmware 2.8.0, which has no OTA service.

### UI

A dedicated **Updates** page in both apps (sidebar entry) shows:

- current app and firmware versions;
- a *Check now* action and release notes link;
- *Update app* and *Update firmware* actions with progress, cancel and
  actionable errors;
- a one-time toast when an update is available.

There is no automatic install. Firmware updates prefer BLE and fall back to
USB when the pad is not paired.

### CI and release

- `scripts/release_manifest.py` builds and signs the manifest; CI runs it after
  assets are uploaded to a draft release.
- Firmware is compiled with the version from `VERSION` (both the `HELLO`
  string and `esp_app_desc_t.version`), and CI asserts manifest = app
  descriptor.
- The Windows job builds the Inno Setup installer; the existing portable exe
  remains.
- `SHA256SUMS.txt` remains for manual verification.
- Naming checks and the tag/VERSION guard stay in place.

## Constraints

- ESP32-C3, arduino-esp32 3.3.5, NimBLE-Arduino 2.5.2, FQBN
  `esp32:esp32:esp32c3:CDCOnBoot=cdc`, partition scheme `default`.
- Linux app: Python 3.10+, GTK4/Libadwaita, GTK's Gio D-Bus for BLE, stdlib
  networking; new Debian dependencies only `python3-cryptography` and
  `esptool`.
- Windows app: Python 3.12, PySide6, bleak; new requirements only
  `cryptography` and `esptool`.
- HTTPS only; verify the manifest signature before reading any manifest field
  used for an install decision.
- Never install an artifact whose SHA-256 or signature does not match.
- Never install automatically; every install starts from a user action.
- NVS contents (keymaps, timings, name, bonds) must survive every update path.
- One version number everywhere: `VERSION`, `HELLO`, app descriptor, manifest.

## Non-goals

- WiFi OTA, secure boot, flash encryption, delta updates.
- Beta channel in the UI.
- Automatic/unattended app installation.
- apt repository (phase 2), winget publishing.
- macOS or mobile apps.
- Self-update for git-checkout installs.

## Migration and failure behaviour

- Firmware 2.8.0 has no OTA service. The app detects it and offers a one-time
  USB update, then wireless updates afterwards.
- A cancelled or failed app download leaves the running app untouched.
- A failed Linux install (polkit cancelled) keeps the verified file and shows
  a retry.
- An interrupted OTA transfer leaves the inactive slot uncommitted; the pad
  boots the old firmware and the update can be retried.
- A rolled-back or failed boot is visible after reconnect by comparing
  `HELLO` with the expected version.
- If the manifest key cannot be verified, the app reports a security error and
  never falls back to an unsigned manifest.

## Risks

- Custom BLE OTA is the riskiest code: mitigated by committing the boot
  partition only after validation and signature checks, by bootloader
  rollback, and by USB recovery.
- BlueZ and bleak differ in MTU and write flow control; both platforms need
  hardware testing.
- SignPath may reject a small project, leaving SmartScreen warnings on first
  install; the update path itself stays signature-verified.
- A compromised CI signing job can sign a malicious release; manual approval,
  protected environments and repository rulesets are the practical boundary.
- Physical access defeats BLE bonding; secure boot is a separate project.
