# Rules for agents working on OctoPad

Read this before changing anything. [`CONTRIBUTING.md`](CONTRIBUTING.md) and
[`docs/RELEASING.md`](docs/RELEASING.md) apply too.

## Every change is released

The maintainer's standing instruction: any finished change, however small, is
released right away as a new stable version. You do not need to ask before
committing to `main`, tagging and pushing the release. This covers only the
release of the change you were asked to make; anything else (deleting releases,
rewriting history, editing a published release) still needs a yes.

A request that changes no file (a question, a diagnosis) releases nothing.

## Choose the version number

Bump from the current `VERSION`. Reset the numbers to the right of the one you
raise.

| Size | Bump | Example from 2.9.1 | Use for |
|------|------|--------------------|---------|
| Minor | +0.0.1 | 2.9.2 | bug fixes, small tweaks, docs, CI |
| Medium | +0.1.0 | 2.10.0 | a new feature or a noticeable change in behaviour |
| Major | +1.0.0 | 3.0.0 | breaking changes: the app and firmware need each other's new version, settings or pairings are lost, or a large redesign |

The maintainer's words: minor `+0.0.1`, medium `+0.1.0`, major `+1.0.0`. If you
cannot tell which fits, ask.

## Write the changelog

The `CHANGELOG.md` section for the version **is** the GitHub release notes, so
write it for a user of the pad, complete and detailed. CI refuses a release
whose section is missing or empty.

- Heading: `## [X.Y.Z] - YYYY-MM-DD`, newest first, no `Unreleased` section.
- Group under `### Added`, `### Changed`, `### Fixed`, `### Removed`,
  `### Security`; leave out empty groups.
- List every change since the previous release (`git log vPREVIOUS..HEAD`).
- For a fix, say what the user saw, what caused it and what changed.
- Say what the user must do, for example update the firmware over USB or pair
  again.
- Say what was not tested on real hardware.

## Release steps

1. `python3 scripts/set_version.py X.Y.Z` (never edit `VERSION` or
   `firmware_version.h` by hand).
2. Add the changelog section and update the version on the two places near the
   top of `README.md`.
3. `scripts/check.sh --firmware`. All checks must pass.
4. If the firmware or an updater changed, run the hardware checklist in
   `docs/RELEASING.md` as far as the connected hardware allows.
5. Commit the change, then commit `release: X.Y.Z`, tag `vX.Y.Z` (annotated),
   push `main`, then push the tag.
6. Watch the Build workflow. If it asks for approval of the `release`
   environment, tell the maintainer.
7. Check the result: `gh release view vX.Y.Z` shows the notes and the assets,
   and the signed feed offers the version:
   `python3 -c "from octopad_update import feed; print(feed.load_manifest().version)"`

Never edit a published release. Fix the problem and release a new patch version.

## Code rules

- Keep changes focused and match the existing style. No new runtime dependency
  without agreement.
- Add a test for a bug fix and see it fail before the fix.
- Never commit personal data, tokens or private keys.
- Short, imperative commit messages in English.

## Hardware facts that are easy to get wrong

- Other ESP32-C3 boards share the pad's USB ID. Talk to or flash a board only
  after it identified itself as an OctoPad.
- NimBLE's `NimBLEAddress(bytes, type)` constructor reverses the bytes returned
  by `getVal()`. Rebuild stored addresses through `ble_addr_t`.
- A pad host slot accepts only its own bonded machine. To pair another device,
  switch to an empty slot first.
