# Releasing OctoPad

A stable release is a `v<version>` tag. CI builds the `.deb`, the Windows
installer and portable `.exe` and the firmware image, signs `latest.json`, and
publishes. The apps read
`releases/latest/download/latest.json`, so publishing a release is what offers it
to users. Snapshot builds from `main` never publish a manifest.

## One-time setup

1. **Keys.** Two ECDSA P-256 keys: `app-2026` signs the manifest, `fw-2026`
   signs firmware. The public halves are committed (`octopad_update/keys.py`,
   `firmware_public_key.h`); the private halves live outside the repository.
   For a new fork:
   ```bash
   python3 scripts/gen_signing_keys.py --out ~/.config/octopad/keys --c-header firmware_public_key.h fw-2026
   python3 scripts/gen_signing_keys.py --out ~/.config/octopad/keys app-2026
   ```
   Paste the second command's output into `APP_PUBLIC_KEYS`.
2. **Back up `~/.config/octopad/keys/` offline.** Without these files no
   installed app or pad accepts another update.
3. **Environment.** In GitHub → Settings → Environments create `release`, add
   required reviewers, and limit it to `v*` tags. Then:
   ```bash
   gh secret set APP_SIGNING_KEY --env release < ~/.config/octopad/keys/app-2026.key.pem
   gh secret set FIRMWARE_SIGNING_KEY --env release < ~/.config/octopad/keys/fw-2026.key.pem
   ```
4. **Rulesets.** Restrict who can create `v*` tags and who can change
   `.github/workflows/`.

## Cutting a release

1. `python3 scripts/set_version.py X.Y.Z` (never edit `VERSION` or
   `firmware_version.h` by hand).
2. Add the `## [X.Y.Z]` entry to `CHANGELOG.md` and update the version in the
   first line of `README.md`. That entry becomes the release notes; the release
   job fails without it. Version sizes are defined in [`AGENTS.md`](../AGENTS.md).
3. `scripts/check.sh --firmware`, then the hardware checklist below if the
   firmware or the updater changed.
4. Commit, tag `vX.Y.Z`, push the tag, approve the `release` environment.

The release job creates a draft, uploads the assets, signs and verifies the
manifest, uploads it and only then publishes. A rerun replaces its own draft.

## Verifying a published release

```bash
gh release download vX.Y.Z --dir /tmp/release
(cd /tmp/release && sha256sum -c SHA256SUMS.txt)
python3 scripts/release_manifest.py --verify /tmp/release
```

## If something is wrong

Never edit a published release. Fix the problem and publish a new patch
version.

## Rotating keys

- **App key:** add the new public key to `APP_PUBLIC_KEYS` next to the old one
  and release that, signed with the old key. Sign later releases with the new
  key (`--app-key-id`).
- **Firmware key:** release a firmware that embeds the new public key but is
  signed with the old one. `--verify` checks against the committed header, so
  for that one release verify against the previous `firmware_public_key.h`.

## Hardware checklist

Run before tagging anything that touches the firmware or the updater.

- [ ] 2.8.0 pad updated over USB from the app; keymap, name, timings and bond intact.
- [ ] After that update the wireless **Update firmware** button works without re-pairing
      (if the OS cached the old services, note that re-pairing is needed).
- [ ] Second update over BLE: progress shown, pad reboots, the app shows the new version.
- [ ] After a BLE update, **Update via USB** still takes effect.
- [ ] Tampered firmware (one byte flipped) → `ERR:SIG`, pad still runs the old firmware.
- [ ] Cancel mid-transfer → update cancelled, pad still works.
- [ ] Power removed at 50% → pad boots the old firmware.
- [ ] Older version pushed → `ERR:VERSION`.
- [ ] BLE HID keeps typing during the transfer.
- [ ] Bond removed → OTA characteristics refuse the write.
- [ ] Windows installer: install, in-app update, app restarts; USB update from the `.exe`.
- [ ] `.deb`: in-app update, cancel the password prompt once, retry, app restarts.
- [ ] Same BLE checks on Windows (`bleak`) and Linux (BlueZ).
