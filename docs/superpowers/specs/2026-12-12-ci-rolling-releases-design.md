# Rolling CI releases — design

**Date:** 2026-12-12
**Status:** approved

## Intent

Every push to `main` must leave publicly downloadable, immediately usable
packages on GitHub, without waiting for a version tag. Stable releases stay
tied to `v*` tags.

## Today

`build.yml` builds a `.deb`, a Windows `.exe` and the firmware `.bin` on every
push, but uploads them only as Actions artifacts (login required, 90-day
expiry). The public Release is created only from a `v*` tag.

## Approaches considered

1. **Rolling pre-release (chosen).** One prerelease tagged `snapshot`, moved to
   the newest `main` commit on every push. Assets: `.deb`, `.exe`, firmware
   `.bin`, `SHA256SUMS.txt`. Stable tags still publish normal releases.
2. **A new stable patch release per push.** Simple, but version numbers inflate
   and the Releases page fills with near-identical entries.
3. **Artifacts only, cleaned up.** Does not give anonymous downloads, so it
   misses the goal.

## Decisions

- Snapshot version is `<VERSION>-0.dev.<YYYYMMDD>.g<sha>` (Debian-sortable below
  the matching stable version). The same string is stamped into the bundled
  `VERSION`, so the app reports the snapshot identity. Debian's usual `~` prefix
  is avoided because GitHub renames release assets, replacing `~` with `.`, which
  would make the downloads disagree with `SHA256SUMS.txt`.
- Stable tag builds fail if the tag does not match `VERSION`.
- Both kinds publish `SHA256SUMS.txt`.
- The snapshot release is recreated on every push (the tag is moved first), so
  stale SHAs never accumulate and the rolling build stays at the top of the
  Releases page.
- Packaging waits for lint, unit tests and the Windows UI smoke test.
- Arduino core/library downloads are cached; pip is cached for the Windows app.
- Branch builds cancel their superseded runs; tag builds never cancel.

## Constraints

- GitHub-hosted runners only; `GITHUB_TOKEN` with `contents: write` for publish
  jobs, no extra secrets.
- Existing action versions in the repository are kept (`checkout@v7`,
  `setup-python@v7`, `upload-artifact@v7`, `download-artifact@v8`); the new
  cache step uses `actions/cache@v6`.
- The firmware compile stays `esp32:esp32:esp32c3:CDCOnBoot=cdc` with
  NimBLE-Arduino 2.5.2.

## Non-goals

- No automatic version bump, no auto-created `v*` tags.
- No AppImage/Flatpak/MSI packaging in this change.

## Risks

- Moving the `snapshot` tag is a force-push on a tag; the repository has no tag
  protection. A cancelled main run publishes nothing, which is desired.
- The Windows and publish steps can only be proven on the GitHub runner; local
  proof covers YAML parsing, the Debian dev version and the test suite.
