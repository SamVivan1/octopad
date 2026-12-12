# Rolling CI Releases Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every push to `main` publishes public, downloadable packages as a rolling prerelease, while `v*` tags still publish stable releases.

**Architecture:** `build.yml` gains a `checks` gate, a version job that emits a Debian-sortable dev version for branch builds, cached Arduino/Python setup, and a `publish-snapshot` job that moves the `snapshot` tag and refreshes one prerelease. Stable tag builds keep the existing release job, now with checksums and a tag/VERSION guard.

**Tech Stack:** GitHub Actions YAML, reusable workflows, composite action, `gh` CLI, Debian packaging.

**Spec:** `docs/superpowers/specs/2026-12-12-ci-rolling-releases-design.md`

## Global Constraints

- Runner-provided tools only; publishing uses `GITHUB_TOKEN` (`contents: write`), no new secrets.
- Keep existing action majors: `checkout@v7`, `setup-python@v7`, `upload-artifact@v7`, `download-artifact@v8`, `arduino/setup-arduino-cli@v2`. New cache step: `actions/cache@v6`.
- ESP32 core `esp32:esp32@3.3.5`, NimBLE `NimBLE-Arduino@2.5.2`, FQBN `esp32:esp32:esp32c3:CDCOnBoot=cdc`.
- Snapshot version format: `<VERSION>-0.dev.<YYYYMMDD>.g<7-char-sha>`; Debian version is the same string. (`~` would sort correctly in Debian but GitHub renames it to `.` in release assets, breaking `SHA256SUMS.txt`.)
- Stable tag `vX.Y.Z` must equal the `VERSION` file or the run fails.
- Snapshot release tag is `snapshot`; stable releases keep `--generate-notes`.

## Review Focus

- A push to `main` where `VERSION` changed: the snapshot must sort *below* the eventual stable version (`~`), or apt would refuse the downgrade to stable.
- A tag build whose tag and `VERSION` disagree: must fail before publishing.
- A second push to `main` while the first is building: the first run must be cancelled and publish nothing.
- A broken commit (failing lint/test/smoke): no build or release may run.
- Repeated snapshot publishes: old assets from earlier commits must not remain downloadable.

---

### Task 1: Shared Arduino setup action

**Files:**
- Create: `.github/actions/setup-arduino/action.yml`
- Modify: `.github/workflows/firmware.yml` (replace the two install steps)

**Interfaces:**
- Produces: composite action `./.github/actions/setup-arduino` that leaves `arduino-cli` on PATH with the ESP32 core and NimBLE library installed, cached by pinned versions.

- [ ] **Step 1: Write the composite action**

```yaml
name: Set up Arduino
description: Install arduino-cli plus the pinned ESP32 core and NimBLE library, with a cache.

runs:
  using: composite
  steps:
    - uses: arduino/setup-arduino-cli@v2
    - uses: actions/cache@v6
      with:
        path: |
          ~/.arduino15
          ~/Arduino/libraries
        key: arduino-${{ runner.os }}-esp32-3.3.5-nimble-2.5.2
    - name: Install ESP32 core and NimBLE
      shell: bash
      run: |
        set -euo pipefail
        arduino-cli core update-index
        arduino-cli core install esp32:esp32@3.3.5
        arduino-cli lib install "NimBLE-Arduino@2.5.2"
```

- [ ] **Step 2: Use it in `firmware.yml`**

Replace the `Install arduino-cli`, `Install ESP32 core` and `Install NimBLE library` steps with:

```yaml
      - uses: actions/checkout@v7
      - uses: ./.github/actions/setup-arduino
      - name: Compile sketch
        run: arduino-cli compile --fqbn esp32:esp32:esp32c3:CDCOnBoot=cdc .
```

- [ ] **Step 3: Verify the YAML parses**

Run: `python3 -c "import yaml,glob; [yaml.safe_load(open(p)) for p in glob.glob('.github/**/*.yml', recursive=True)]; print('ok')"`
Expected: `ok`

- [ ] **Step 4: Commit**

```bash
git add .github/actions/setup-arduino/action.yml .github/workflows/firmware.yml
git commit -m "ci: cache the ESP32 toolchain behind a shared setup action"
```

### Task 2: Checks gate, version resolver and cached builds

**Files:**
- Modify: `.github/workflows/lint.yml` (add `workflow_call`, drop the `push` trigger)
- Modify: `.github/workflows/build.yml` (concurrency, `checks`, version outputs, stamping, caches, retention)
- Create: none

**Interfaces:**
- Consumes: `./.github/workflows/lint.yml` as a reusable workflow; `./.github/actions/setup-arduino` from Task 1.
- Produces: `version` job outputs `asset` (version token used in file names and the bundled `VERSION`) and `deb` (full Debian version).

- [ ] **Step 1: Make lint reusable and remove the duplicate push trigger**

`on:` becomes:

```yaml
on:
  pull_request:
  workflow_call:
  workflow_dispatch:
```

- [ ] **Step 2: Add concurrency and the checks job**

At the top level of `build.yml`, after `permissions`:

```yaml
concurrency:
  group: build-${{ github.ref }}
  cancel-in-progress: ${{ github.ref_type == 'branch' }}
```

Add the first job:

```yaml
jobs:
  checks:
    name: Lint, tests and UI smoke
    uses: ./.github/workflows/lint.yml
```

- [ ] **Step 3: Rewrite the version resolver**

The `version` job reads `VERSION`, validates tags, and writes:

```bash
set -euo pipefail
APP="$(cat VERSION)"
if [[ "${GITHUB_REF}" == refs/tags/v* ]]; then
  TAG="${GITHUB_REF_NAME#v}"
  if [[ "$TAG" != "$APP" ]]; then
    echo "::error::Tag ${GITHUB_REF_NAME} does not match VERSION ${APP}"
    exit 1
  fi
  KIND="stable"
  ASSET="$APP"
  DEB="${APP}-1"
else
  SHA="${GITHUB_SHA:0:7}"
  STAMP="$(date -u +%Y%m%d)"
  KIND="snapshot"
  ASSET="${APP}-0.dev.${STAMP}.g${SHA}"
  DEB="$ASSET"
fi
{
  echo "asset=${ASSET}"
  echo "deb=${DEB}"
} >> "$GITHUB_OUTPUT"
echo "Building OctoPad ${ASSET} (${KIND})"
```

Job outputs: `kind`, `asset`, `deb` from `steps.v.outputs`.

- [ ] **Step 4: Gate builds, stamp the version and add caching**

- Every build job: `needs: [ version, checks ]`.
- `build-deb`: after tool install, `run: echo "${{ needs.version.outputs.asset }}" > VERSION`; keep `build_deb.sh "${{ needs.version.outputs.deb }}" dist`.
- `build-exe`: `setup-python` gains `cache: pip` and `cache-dependency-path: windows-app/requirements.txt`; stamp `VERSION` with `shell: bash` (PowerShell `>` writes UTF-16 and would break the version reader); rename with `${{ needs.version.outputs.asset }}`.
- `build-firmware`: use `./.github/actions/setup-arduino`; rename with `${{ needs.version.outputs.asset }}`.
- All uploads: `retention-days: 14`.

- [ ] **Step 5: Verify the YAML parses and expressions are consistent**

Run: `python3 -c "import yaml; yaml.safe_load(open('.github/workflows/build.yml')); yaml.safe_load(open('.github/workflows/lint.yml')); print('ok')"`
Expected: `ok`

- [ ] **Step 6: Commit**

```bash
git add .github/workflows/build.yml .github/workflows/lint.yml
git commit -m "ci: gate packaging on checks and resolve dev versions"
```

### Task 3: Publish the rolling prerelease and checksum stable assets

**Files:**
- Modify: `.github/workflows/build.yml`

**Interfaces:**
- Consumes: `version` outputs `asset`; build artifacts from Task 2.
- Produces: release tag `snapshot` with assets `octopad_*` and `SHA256SUMS.txt`.

- [ ] **Step 1: Add the snapshot job**

```yaml
  publish-snapshot:
    name: Publish latest build (main)
    if: github.ref == 'refs/heads/main'
    needs: [ version, build-deb, build-exe, build-firmware ]
    runs-on: ubuntu-latest
    permissions:
      contents: write
    steps:
      - uses: actions/checkout@v7
      - uses: actions/download-artifact@v8
        with:
          path: dist
          merge-multiple: true
      - name: Checksums
        run: |
          set -euo pipefail
          cd dist
          sha256sum octopad_* > SHA256SUMS.txt
          cat SHA256SUMS.txt
      - name: Release notes
        run: |
          set -euo pipefail
          cat > notes.md <<EOF
          Rolling build of main at ${GITHUB_SHA}.

          Version: ${{ needs.version.outputs.asset }}
          Commit: ${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}/commit/${GITHUB_SHA}
          Run: ${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}/actions/runs/${GITHUB_RUN_ID}

          This pre-release is replaced on every push to main. Stable versions
          are published from v* tags.

          Linux: sudo apt install ./octopad_*_all.deb
          Windows: run the .exe (no Python needed)
          Firmware: flash the .bin with the OctoPad app or arduino-cli
          Verify: sha256sum -c SHA256SUMS.txt
          EOF
      - name: Move the snapshot tag
        run: |
          set -euo pipefail
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git tag -f snapshot "$GITHUB_SHA"
          git push --force origin refs/tags/snapshot
      - name: Publish or refresh the pre-release
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          set -euo pipefail
          # Recreate, rather than edit: GitHub lists releases by creation date,
          # so an edited pre-release would sink below newer stable releases.
          if gh release view snapshot >/dev/null 2>&1; then
            gh release delete snapshot --yes
          fi
          gh release create snapshot dist/* --title "Latest build (main)" \
            --notes-file notes.md --prerelease
```

- [ ] **Step 2: Add checksums to the stable release job**

In the existing `release` job, after downloading artifacts:

```yaml
      - name: Checksums
        run: |
          set -euo pipefail
          cd dist
          sha256sum octopad_* > SHA256SUMS.txt
          cat SHA256SUMS.txt
```

- [ ] **Step 3: Verify the YAML parses**

Run: `python3 -c "import yaml; yaml.safe_load(open('.github/workflows/build.yml')); print('ok')"`
Expected: `ok`

- [ ] **Step 4: Commit**

```bash
git add .github/workflows/build.yml
git commit -m "ci: publish a rolling prerelease from main"
```

### Task 4: Document the download paths

**Files:**
- Modify: `README.md` (Prebuilt Packages & CI/CD section)
- Modify: `CHANGELOG.md` (2.8.0 section)

**Interfaces:**
- Consumes: release tag names and asset naming from Task 3.

- [ ] **Step 1: Rewrite the README packaging section**

State that:
- every push to `main` refreshes the **[Latest build](https://github.com/SamVivan1/octopad/releases/tag/snapshot)** prerelease (`.deb`, `.exe`, firmware `.bin`, `SHA256SUMS.txt`);
- snapshots are named `octopad_<version>-0.dev.<date>.g<sha>…` and sort below the matching stable version;
- stable releases come from `v*` tags and are the ones `/releases/latest` points at;
- verify downloads with `sha256sum -c SHA256SUMS.txt`;
- Actions artifacts remain for CI inspection but expire.

- [ ] **Step 2: Add a CI/CD entry to the changelog**

Under `## [2.8.0]`, add a `### CI/CD` section describing the rolling build, checksums, gating and caches.

- [ ] **Step 3: Commit**

```bash
git add README.md CHANGELOG.md
git commit -m "docs: explain the rolling build and stable releases"
```

### Task 5: End-to-end local verification

**Files:** none

- [ ] **Step 1: Confirm every workflow still parses**

Run: `python3 -c "import yaml,glob; [yaml.safe_load(open(p)) for p in glob.glob('.github/**/*.yml', recursive=True)]; print('ok')"`
Expected: `ok`

- [ ] **Step 2: Prove the snapshot Debian version is valid and sorts below stable**

```bash
./packaging/deb/build_deb.sh '2.8.0-0.dev.20261212.gabc1234' /tmp/octopad-snapshot-deb
dpkg-deb -f /tmp/octopad-snapshot-deb/octopad_2.8.0-0.dev.20261212.gabc1234_all.deb Version
dpkg --compare-versions '2.8.0-0.dev.20261212.gabc1234' lt '2.8.0-1' && echo "sorts below stable"
```
Expected: version echoed, then `sorts below stable`.

- [ ] **Step 3: Run the repository gate**

Run: `bash scripts/check.sh`
Expected: `==> All checks passed`.

- [ ] **Step 4: Review the diff for stray files**

Run: `git status --short`
Expected: only the intended workflow/docs changes (no build output, no `notes.md`, no caches).
