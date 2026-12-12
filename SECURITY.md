# Security Policy

## Reporting a Vulnerability

Please do **not** open a public issue for security problems. Instead, report
them privately via GitHub's [Security Advisories](https://github.com/SamVivan1/octopad/security/advisories/new)
or by e-mail to the maintainer listed on the repository profile. We aim to
acknowledge reports within a few days.

## How OctoPad handles data

- The desktop applications run **entirely on your machine**. There is no
  telemetry and no OctoPad-operated server.
- **Home Assistant** access tokens are stored locally, in
  `~/.config/octopad/ha_config.json` (Linux) or
  `%APPDATA%\OctoPad\ha_config.json` (Windows), with owner-only permissions
  where the OS supports it. They are sent only to the Home Assistant URL you
  configure.
- **Configuration** (button mappings, timing, presets) lives in the same config
  directory. It does not contain secrets unless you put them in an action.
- The firmware stores the device name, the active mode, the input-link
  preference, the timing parameters and the standalone HID action table
  (synced from the app) in NVS. It does not store Home Assistant credentials.
  Keep in mind that a text action you configure is part of that table.

## Updates

- The app downloads `latest.json` from GitHub Releases over HTTPS and checks its
  ECDSA P-256 signature before using anything in it. Downloads must match the
  signed size and SHA-256.
- Firmware sent over Bluetooth is signed with a separate key. The pad accepts it
  only on a bonded, encrypted link, only if newer than what it runs, and commits
  it only after the signature verifies.
- There is **no secure boot or flash encryption**: anyone with physical access
  can flash unsigned firmware over USB or read the pad's storage.
- Report a leaked or lost signing key the same way as a vulnerability.

## Scope

In scope: the firmware (`octopad.ino`), the Linux and Windows applications, and
the packaging/CI workflows in this repository. Out of scope: vulnerabilities in
third-party dependencies (please report those upstream) and issues that require
physical access to an already-unlocked machine.
