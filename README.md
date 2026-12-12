# 🎛️ OctoPad v2.9.2

[![ESP32](https://img.shields.io/badge/Microcontroller-ESP32--C3-red.svg?logo=espressif)](https://www.espressif.com/)
[![Connectivity](https://img.shields.io/badge/Connectivity-BLE%20HID%20%7C%20USB--Serial-blue.svg)](https://github.com/SamVivan1/octopad)
[![Platform](https://img.shields.io/badge/Platform-Linux%20%7C%20Windows-0078D6.svg?logo=windows&logoColor=white)](https://github.com/SamVivan1/octopad)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**OctoPad v2.9.2** is an 8-key wireless mechanical macropad based on the **ESP32-C3 SuperMini** with **Bluetooth Low Energy (BLE HID)** and **USB Serial** connectivity. It is complemented by **native desktop applications** — **GTK4 + Libadwaita on Linux** and **PySide6/Qt6 on Windows** — for configuring keys, monitoring hardware events, and **Home Assistant** integration — no web server, no Docker.

---

## ✨ Key Features

- **8 Mechanical Keys with Multi-Trigger**:
  - **Single Click (1x)**: Executes a standard shortcut with instant response.
  - **Double Click (2x)**: Detects a double click with LED feedback blinking twice.
  - **Hold / Long Press (HOLD)**: Press and hold a key for > 450ms with LED feedback blinking three times.
- **Dual Layer / Mode Switcher**:
  - **Desktop Mode**: Daily shortcuts, navigation, and OS productivity (Status LED ON).
  - **Home Assistant Mode**: IoT shortcuts and smart home automation (Status LED OFF).
- **Dedicated System Key (B1 / GPIO 20)**:
  - Single Click: Toggle layer (*Desktop Mode* ↔ *Home Assistant Mode*).
  - Hold / Long Press: **switch host** by default (next paired machine);
    remappable to any action, including a fixed Host 1 / Host 2 target.
- **Two hosts, two keymaps**: keep a Linux and a Windows machine paired at the
  same time. Each machine owns one keymap on the pad (its own Desktop/HA
  layers) and switching drops only the live link — the other machine's
  Bluetooth is never turned off or unpaired.
- **Standalone HID Mode**: the pad is also a BLE keyboard. Actions synced from
  the app keep working after the app is closed — no extra hardware, no dongle.
- **Native Desktop Application (GTK4 + Libadwaita)**:
  - Visual interactive 8-key mechanical chassis with a per-trigger action inspector (1x / 2x / hold).
  - **Live Hardware Event Monitor**: on-screen key press animations in real time when the physical switch is pressed.
  - **Serial Console**: hardware log + send commands to the macropad from within the app.
  - **Profiles** page: save, import & export key mapping profiles (`.json`) + built-in presets.
  - **Serial** and **Home Assistant** status pills directly in the header.
  - **Input link** (Settings → Connection): **Auto** (USB cable wins, Bluetooth
    takes over when unplugged), **Wired**, or **Bluetooth** — switchable in
    software, no extra hardware. Only the active link runs actions, so having
    the cable plugged in while Bluetooth is connected no longer fires a key
    twice.
- **Native Linux Ubuntu Support**:
  - Ready to connect via BLE Keyboard or a USB Serial cable.
  - **Native desktop application** (GTK4 + Libadwaita) — just like Vial / OpenRGB, with a tray icon and optional autostart, not a headless daemon.
  - Ubuntu `.desktop` application scanner + button launcher without editing scripts.
  - **Native Home Assistant**: call HA services (`light.toggle`, `automation.trigger`, ...)
    directly from the application via the REST API — no bash script, no `curl`.
  - Fallback to webhook & bash script modes if still needed.

---

## 📌 Hardware Specifications & Pinout

Uses an **ESP32-C3 SuperMini** microcontroller with an active-LOW switch configuration (*Active-LOW / Internal Pull-Up*):

| Component | Physical Pin (GPIO) | Default Function | Description |
| :--- | :---: | :--- | :--- |
| **Status LED** | `GPIO 4` | Mode Indicator & Blink Feedback | ON = Desktop Mode, OFF = HA Mode |
| **Button 1** | `GPIO 20` | Mode Switch | Single: Toggle Mode, Hold: free for a custom action |
| **Button 2** | `GPIO 9` | Open Terminal | Default action (`open_terminal`) |
| **Button 3** | `GPIO 2` | Screenshot (Area) | Default action (`screenshot_interactive`) |
| **Button 4** | `GPIO 1` | Toggle Mic Mute | Default action (`mic_toggle_mute`, app only) |
| **Button 5** | `GPIO 21` | Volume Up (+5%) | Default action (`volume_up_5`) |
| **Button 6** | `GPIO 10` | Volume Down (-5%) | Default action (`volume_down_5`) |
| **Button 7** | `GPIO 3` | Lock Session | Default action (`lock_screen`) |
| **Button 8** | `GPIO 0` | Macro | Ctrl+Alt+Shift + 8 / U / J (1x / 2x / hold) |

### ⏱️ Timing Parameters (Timing Engine)
* **Debounce Filter**: `25 ms` (filters mechanical switch bounce)
* **Click Timeout**: `250 ms` (maximum interval between taps for double-click detection)
* **Hold Timeout**: `450 ms` (press duration required to trigger the Long Press action)

---

## 🗺️ Default Mapping (Keymap Layers)

The default profile uses system actions (terminal, screenshot, volume, lock)
for B2–B7; only B8 ships with keyboard shortcuts. Every slot can be reassigned
in the app.

### 1. Desktop Mode (LED GPIO 4: ON)
| Key | Single Click (1x) | Double Click (2x) | Hold / Long Press |
| :---: | :---: | :---: | :---: |
| **B1** | *Toggle to HA Mode* | *None* | *None* |
| **B2** | Open Terminal | *None* | *None* |
| **B3** | Screenshot (Area) | *None* | *None* |
| **B4** | Toggle Mic Mute † | *None* | *None* |
| **B5** | Volume Up (+5%) | *None* | *None* |
| **B6** | Volume Down (-5%) | *None* | *None* |
| **B7** | Lock Session | *None* | *None* |
| **B8** | `Ctrl+Alt+Shift+8` | `Ctrl+Alt+Shift+U` | `Ctrl+Alt+Shift+J` |

### 2. Home Assistant Mode (LED GPIO 4: OFF)
| Key | Single Click (1x) | Double Click (2x) | Hold / Long Press |
| :---: | :---: | :---: | :---: |
| **B1** | *Toggle to Desktop Mode* | *None* | *None* |
| **B2–B8** | *HA Key 1–7* (pick an entity) | *None* | *None* |

† Mic mute is the only default action that needs the desktop app running;
terminal, screenshot, volume and lock also work in standalone mode.

---

## ⌨️ Standalone Mode (no app)

The pad has its own BLE HID keyboard, so it keeps working when the OctoPad
application is closed or not running.

1. Flash firmware 2.8.0 or newer.
2. Open the app **with the USB cable** and copy the keymap to the pad: **Settings → Connection → Standalone actions → Sync** (Linux) or **Profiles → Standalone (no app) → Sync actions to pad** (Windows). Saving the profile and reconnecting the cable also sync.
3. Pair the pad once from the OS Bluetooth settings — it advertises as a
   keyboard named after the device (default **OctoPad**).
4. Close the app. After ~8 s the pad switches to standalone mode on its own.

| Action | Works without the app? |
| --- | --- |
| Shortcut (modifier + key) | ✅ |
| Text (ASCII, up to 64 characters) | ✅ |
| Volume up/down/mute, media keys | ✅ |
| Screenshot (Shift+PrtSc), lock (Super+L), terminal (Ctrl+Alt+T) | ✅ |
| Home Assistant, launch-app, multi-step sequences | ❌ 5-blink LED warning |
| Text longer than 64 chars, non-ASCII text | ❌ 5-blink LED warning |

Notes:
- **Flashing while the app is open:** tray menu → **Release USB (for
  flashing)**, run Arduino IDE / `arduino-cli`, then **Reconnect USB**. The
  same control is in Settings → Connection. Bluetooth stays connected, so the
  pad keeps working through the app while the port is released.
- Standalone typing uses the **US keyboard layout**.
- The action table is synced over **USB** (BLE writes are too small for the
  whole table). Re-sync after changing the keymap.
- The pad is a single BLE device: when the OS holds the HID link, the app can
  still attach to the custom service on the same connection, but the reliable
  setup is **USB for the app, Bluetooth for the keyboard**.
- The firmware decides between app and standalone mode from the TX
  subscription, the USB CDC port and the app's `PING`; expect up to 8 s after
  the app closes.

## 🖥️ Two Hosts (Linux + Windows)

The pad stores **two complete keymaps**. Every machine owns one slot; the
desktop app writes only its own slot (`ACT2:`), so changing a key on Linux
never overwrites the Windows keymap.

1. On the first machine, pair the pad normally. The app shows
   **Settings → Hosts → This machine's keymap = Host 1**.
2. Press and hold **B1** on the pad: it switches to Host 2 and opens a pairing
   window (the slot is empty, so any machine may pair).
3. Pair the pad on the second machine and set **This machine's keymap =
   Host 2** in its app. Syncing writes the second keymap.
4. From then on, **B1 hold** (or **Settings → Hosts → Switch**) moves the pad
   between the two machines. The inactive machine keeps its Bluetooth on and
   stays paired; it simply has no live link until you switch back.
5. **FORGET** clears every bond and both slots so both machines can pair again
   from scratch (`FORGET` in the console).

Mapping **Switch Host** to another button/trigger is available in the action
editor (target *Next host*, *Host 1* or *Host 2*). While the slot is empty the
pad advertises unfiltered; once a machine has paired, only that bond can
connect.

## 📁 Repository Structure

```
octopad/
├── octopad.ino               # Arduino / ESP32-C3 firmware
├── README.md                 # Main repository documentation
├── VERSION                   # Application version (used by the packaging CI)
├── .github/workflows/        # CI: lint + tests + build .deb/.exe/firmware
├── tests/                    # pytest suite (config, parsers, link arbitration, state, version)
├── scripts/                  # Developer helpers
│   ├── build_firmware.sh     # Build/flash firmware with arduino-cli
│   ├── check.sh              # Run pyflakes + compileall + pytest (+ firmware)
│   └── smoke_windows.py      # Headless Qt smoke test for the Windows app
├── packaging/deb/            # Debian package builder (build_deb.sh)
├── windows-app/              # Native Windows application (PySide6 / Qt6)
│   ├── octopad.spec          # PyInstaller build definition (.exe)
│   ├── main.py               # QApplication entry point
│   ├── config.py             # Profiles, presets, configuration validation
│   ├── state.py              # Runtime state bus (Qt signal bridge)
│   ├── ui/                   # Qt pages & dialogs
│   ├── app_scanner.py        # Installed application scanner (Start Menu)
│   ├── platform_actions.py   # Local action execution (shortcuts, audio, ...)
│   ├── home_assistant.py     # Home Assistant REST client
│   ├── serial_listener.py    # Serial listener + device identification
│   ├── ble_bridge.py         # BLE GATT client (bleak)
│   ├── tray.py               # System tray icon
│   ├── version.py            # Version read from the repo VERSION file
│   ├── requirements.txt      # Python dependencies (PySide6, bleak, pycaw, ...)
│   ├── run.bat               # Launcher for a manual setup
│   ├── install.ps1           # Installer (PowerShell)
│   └── uninstall.ps1         # Uninstaller (PowerShell)
└── linux-app/                # Native desktop application (GTK4 + Libadwaita)
    ├── main.py               # Adw.Application entry point
    ├── config.py             # Profiles, presets, configuration validation
    ├── state.py              # Runtime state bus (no GTK)
    ├── ui/                   # GTK4 pages & dialogs
    │   ├── window.py         # Main window (sidebar + page stack)
    │   ├── keys_page.py      # 8-keycap grid + action inspector
    │   ├── action_editor.py  # Per-trigger action editor (1x / 2x / hold)
    │   ├── console_page.py   # Serial console (log + send commands)
    │   ├── settings_page.py  # Profiles & Settings page
    │   ├── ha_dialogs.py     # HA connection dialog & Entity Picker
    │   ├── app_picker.py     # Application picker (.desktop)
    │   ├── audio_picker.py   # Audio output picker
    │   ├── util.py           # Shared widgets and helpers
    │   └── css.py            # Custom styles following the GNOME HIG
    ├── app_scanner.py        # Installed application scanner (.desktop)
    ├── system_actions.py     # Local action execution (shortcuts, audio, text, ...)
    ├── home_assistant.py     # Home Assistant REST client (called directly)
    ├── serial_listener.py    # Serial listener + device identification + dispatcher
    ├── ble_bridge.py         # BLE GATT client (bluez D-Bus)
    ├── link_manager.py       # Chooses the active input link + duplicate guard
    ├── tray.py               # StatusNotifierItem tray icon
    ├── version.py            # Version read from the repo VERSION file
    ├── tray-icons/           # StatusNotifierItem icons + generator
    ├── octopad.svg           # Official application vector icon
    ├── run.sh                # Application launcher script
    ├── install.sh            # Install into the Ubuntu Application Menu (Super Key)
    ├── uninstall.sh          # Cleanly remove the application & shortcut
    └── README.md             # Native application documentation
```

### 💻 Running as a Native Linux Application (Recommended)
This application runs like modern peripheral software (**Vial, Piper, Razer Synapse, OpenRGB**): a normal desktop app with a tray icon, not a headless daemon.
1. **Install into the Ubuntu Application Menu**:
   ```bash
   cd linux-app
   ./install.sh
   ```
2. Press the **Super / Windows** key on the keyboard, type **`OctoPad`**, and click the application! A native GTK4 window will open.
3. Or run it directly from the terminal:
   ```bash
   cd linux-app
   ./run.sh
   ```
4. Closing the window hides the app to the **system tray** (the installer also adds an autostart entry that launches it hidden). Use **Quit** in the tray or `Ctrl+Q` to stop the process.

Application pages:
- **Buttons** — 8-keycap grid, Desktop / Home Assistant mode switch, and per-trigger action inspector.
- **Serial Console** — real-time hardware log + command input to send commands to the macropad.
- **Profiles** — save / import / export JSON profiles + built-in presets.
- **Settings** — timing parameters (debounce / click / hold), input link (Auto / Wired / Bluetooth), standalone-action sync, USB release/reconnect, device rename, Home Assistant connection, and application rescan.

### 🏠 Native Home Assistant Connection (Scriptless)
All actions of type **Home Assistant (Native)** are executed directly by the application
to `POST /api/services/<domain>/<service>` — replacing the old `ha-*.sh` scripts.
No IP, token, or entity is hardcoded in the source:
1. Open the application → click the **`HA: ...`** pill in the header (or **Connection** in the Key Inspector).
   The dialog opens immediately — status is read from cache, and the live check runs in the background.
2. Enter the HA URL + **Long-Lived Access Token** (HA → Profile → Security → Long-Lived Access Tokens).
3. **Test Connection** → **Save Connection** → the system automatically scans all interactive entities
   and opens the **Entity Picker** (choose HA, then choose an entity → attach it to a key).
4. Choose a service (`toggle`, `turn_on`, `trigger`, `press`, ...), then **Test** to execute.
5. The token is stored in `~/.config/octopad/ha_config.json`
   (fallback read: `~/.config/home-assistant/env`); entity scan results are cached in
   `~/.config/octopad/ha_entities_cache.json` so they remain visible while HA is offline.
6. All calls are made directly from the Python module `home_assistant.py` —
   there is no local HTTP endpoint or additional service running in the background.

### 🪟 Running as a Native Windows Application (Recommended)
The Windows port follows the Linux app closely with **PySide6 / Qt6**
and needs **Python 3.10+** (required by `bleak` 1.x and later):
1. **Install** — open PowerShell in `windows-app` and run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install.ps1
   ```
   This creates a virtual environment, installs the dependencies, and adds a
   Start Menu shortcut (plus a background/tray autostart entry).
2. Launch **OctoPad** from the Start Menu, or run `run.bat`.
3. Closing the window keeps the app running in the **system tray**; use the tray
   menu to reopen it or quit.

The device talks over USB Serial or **Bluetooth LE** (via `bleak`), identifies
the pad through the same `HELLO:OCTOPAD:<name>:v<version>` handshake and BLE
service UUID as the firmware, and stores its configuration in
`%APPDATA%\OctoPad\`. See [`windows-app/README.md`](windows-app/README.md) for
details.

### 📦 Prebuilt Packages & CI/CD

Every push to `main` builds the three deliverables and refreshes the
**[Latest build](https://github.com/SamVivan1/octopad/releases/tag/snapshot)**
pre-release, so the newest code is always downloadable without a GitHub login:

- `octopad_<version>-0.dev.<date>.g<sha>_all.deb` — Linux
- `octopad_<version>-0.dev.<date>.g<sha>_windows-x64-setup.exe` — Windows installer
- `octopad_<version>-0.dev.<date>.g<sha>_windows-x64.exe` — Windows portable
- `octopad_<version>-0.dev.<date>.g<sha>_firmware.bin` — ESP32-C3
- `SHA256SUMS.txt` — checksums

Pushing a `v*` tag publishes a **stable release** instead — the one
[`/releases/latest`](https://github.com/SamVivan1/octopad/releases/latest)
points at. A tag whose version differs from `VERSION` fails the build, and
snapshot versions carry `-0.dev`, so apt treats them as older than the matching
stable release.

Packaging waits for lint, the unit-test suite and the Windows UI smoke test, so
only a green commit is published. The ESP32 toolchain and pip downloads are
cached, and a newer push cancels the superseded build of the same branch.
Verify a download before running it:

```bash
sha256sum -c SHA256SUMS.txt
```

- **Linux (.deb)** — install with:
  ```bash
  sudo apt install ./octopad_*_all.deb
  ```
  Pulls the GTK4 / Libadwaita dependencies, adds the *OctoPad* entry to the
  application menu and a background/tray autostart entry. Remove with
  `sudo apt remove octopad`.
- **Windows** — run `octopad_*_windows-x64-setup.exe` (installs for your user,
  no administrator rights). The portable `octopad_*_windows-x64.exe` also works
  but does not update itself. No Python installation required.
- **Firmware (.bin)** — flash `octopad_*_firmware.bin` with the app's
  release/reconnect flow and `arduino-cli`, or with `esptool.py`.

#### Updating

Open the **Updates** page in the app. A stable install from the `.deb` or the
Windows installer updates itself; checkouts and the portable `.exe` update by
hand. The pad's firmware updates over Bluetooth from the same page. Pads on
firmware 2.8.0 or older need one **Update via USB** first. Nothing is installed
without a click, and development builds never offer updates. Maintainers: see
[`docs/RELEASING.md`](docs/RELEASING.md).

Workflow artifacts (14-day retention) remain on each run page for CI
inspection; the Releases page is the public download path. Pull requests that
touch `octopad.ino` are compile-checked by the
[`Firmware`](.github/workflows/firmware.yml) workflow.

### 🏷️ Device Naming & Identification (BYO board)
Your DIY build does not have to be called *OctoPad*. The firmware and app agree
on a small identity protocol so any name works:

- The firmware advertises a **project-unique Bluetooth service UUID**
  (`6f63746f-7061-4430-8001-000000000001`; the prefix spells “octo"), and prints
  an identity line on boot / on demand:
  `HELLO:OCTOPAD:<device-name>:v<version>` (over USB serial and as the TX value
  over Bluetooth). The app recognises the pad by this signature — not by name.
- **Rename your pad** from the app: **Settings → Device → Rename…** (over USB
  serial). The name is stored on the ESP32 (NVS) and survives reflashing the app.
  From the console you can also send `NAME:My Pad`.
- Device commands (accepted over USB serial **and** the Bluetooth RX
  characteristic):

  | Command | Reply | Effect |
  | --- | --- | --- |
  | `WHO` / `VERSION` | `HELLO:…` / `VERSION:…` | Print the identity line |
  | `HELP` | `HELP:…` | List the supported commands |
  | `NAME:<text>` | `NAME:OK:<text>` | Rename + persist the pad |
  | `TIMING:<d>,<c>,<h>` | `TIMING:OK:…` | Set debounce / click / hold (ms) |
  | `MODE:DESKTOP\|HA` | `MODE: …` | Switch layer + persist |
  | `LINK:AUTO\|USB\|BLE` | `LINK:OK:…` | Choose which transport sends key events, persist |
  | `HOST:<1\|2\|NEXT>` | `HOST:OK:<n>` | Switch keymap/host; drops the live link only |
  | `ACT2:<host>,<m>,<b>,<t>,<type>,<mods>,<key>,<hex>` | — | Stage one action on a host slot |
  | `ACT:<m>,<b>,<t>,<type>,<mods>,<key>,<hex>` | — | Legacy form: stage on the current host |
  | `ACTCLR[:<host>]` | — | Clear the staged table (one host, or both without a suffix) |
  | `ACTSAVE` | `ACTSAVED` | Commit the staged table to NVS |
  | `FORGET` | `FORGET:OK` | Delete every bond and both host slots, reopen pairing |
  | `PING` | — | Keep the app marked present (standalone switch) |
  | `SAVE` | `SAVED` | Persist name, mode, link, host and timings |
  | `INFO` | `INFO:…` | Dump name, mode, link, host, app/hid, action count and timings |
  | `RESET` | `RESET:OK` | Restore default timings + Auto link + Desktop mode |
  | `RESTART` | `REBOOTING` | Reboot the ESP32 |

  The firmware also runs a task watchdog: if the main loop ever hangs, the pad
  reboots itself automatically.

  The app sends `TIMING:` automatically whenever it connects or saves, over
  **whichever link is active** (USB serial or Bluetooth), so the pad always
  matches the values shown in **Settings → Timing Parameters**.

To remove the application shortcut and icon from the Ubuntu system:
```bash
cd linux-app
./uninstall.sh
```

---

## 🐧 Configuration on Linux Ubuntu

### 1. USB Serial Access Permission
So that the desktop app (and flashing tools such as `arduino-cli`) can use the serial port:
```bash
# Add your user to the dialout group
sudo usermod -a -G dialout $USER

# Grant permission to the ttyUSB or ttyACM port
sudo chmod a+rw /dev/ttyUSB0    # or /dev/ttyACM0
```
*(After running the commands above, log out and log back in for the group to take effect).*

### 2. Bluetooth BLE Pairing on Ubuntu
1. Turn on Bluetooth on your Ubuntu PC.
2. Power on the ESP32 OctoPad.
3. Open **Settings -> Bluetooth** on Ubuntu.
4. Find the device named **`OctoPad`**, then click **Connect**.

---

## 🛠️ Flashing Firmware to the ESP32

1. Open the Arduino IDE.
2. Add the ESP32 Board URL if not already present:
   `https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json`
3. Select the board: **ESP32C3 Dev Module** (or whichever ESP32-C3 board you use).
4. Install the required library:
   - `NimBLE-Arduino` (by h2zero) — `Preferences` is built into the ESP32 core.
5. **Tools → USB CDC On Boot → Enabled** (the SuperMini uses the native USB
   serial port; with it disabled `Serial` goes to UART0 and the app cannot talk
   to the pad).
6. Open the file [`octopad.ino`](octopad.ino).
7. Plug the USB-C cable into the ESP32 and click **Upload**.

### ⚡ Building from the command line (arduino-cli)

Prefer the terminal (or CI-like reproducibility)? The helper script installs the
exact core/library versions and compiles the sketch:

```bash
# Compile only — produces build/octopad.ino.bin
scripts/build_firmware.sh

# Compile and flash to an auto-detected board
scripts/build_firmware.sh --upload

# Flash to a specific port
scripts/build_firmware.sh --upload --port /dev/ttyACM0
```

Override versions if needed with `FQBN`, `CORE_VER` and `NIMBLE_VER` environment
variables. The default FQBN includes `CDCOnBoot=cdc`; keep that option when
overriding it, otherwise the built firmware talks on UART0 instead of the USB
port. Before opening a pull request, run the full local check (Python lint +
tests + firmware compile):

```bash
scripts/check.sh
```

Because the Windows app is Qt, it can also be exercised headlessly — this builds
the main window, every page and dialog without a display (used by CI to validate
the Windows app on every pull request):

```bash
pip install -r windows-app/requirements.txt
python scripts/smoke_windows.py
```

---

## 👤 Author & License

Created by **SamVivan** and the OctoPad contributors.

This project is open-source under the [MIT License](LICENSE). Feel free to fork,
modify, and adapt it to your homelab setup — contributions are welcome (see
[CONTRIBUTING.md](CONTRIBUTING.md)).