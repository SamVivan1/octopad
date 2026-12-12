# OctoPad for Windows

Native Windows application (PySide6 / Qt6) for the OctoPad 8-key macropad.
It talks to the pad over USB Serial or Bluetooth Low Energy, runs the mapped
actions locally, and integrates with Home Assistant over its REST API — no web
server, no external scripts.

## Requirements

- Windows 10 or 11
- Python 3.10+ (from [python.org](https://www.python.org/) or the Microsoft Store)

## Install

Open PowerShell in this folder and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

This creates a `.venv`, installs the dependencies, and adds an OctoPad shortcut
to the Start Menu (plus a background/tray autostart entry).

Run it afterwards with the Start Menu shortcut, or:

```bat
run.bat
```

### Manual install

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

## Features

- **Buttons** — map Single / Double / Hold on each of the 8 keys to one or more
  actions (shortcuts, text, media, audio-output switching, app launch, system
  presets, scripts, Home Assistant services/webhooks, delays, mode toggle,
  switch host).
- **Two hosts** — this machine owns one of the pad's two keymaps
  (**Settings → Hosts**); the pad switches between the paired machines with
  **B1 hold** or the **Switch** button, without unpairing either one.
- **Serial console** — live hardware log and a command box to send commands
  (`WHO`, `PING`, `INFO`, `NAME:<text>`, `TIMING:...`, `HOST:NEXT`) to the pad.
- **Profiles** — import/export JSON profiles, built-in presets, your own saved
  presets, **standalone-action sync** (the pad keeps working when the app is
  closed) and **Release/Reconnect USB** for flashing.
- **Settings** — debounce/click/hold timings, host keymap, Home Assistant
  connection, application rescan, and device rename.
- **Tray** — open the app, check USB/BLE status, release or reconnect the USB
  port, and quit.
- **Home Assistant** — native REST client with an entity picker, no scripts.

## Device discovery

The app identifies the pad by its OctoPad service UUID over BLE and by the
`HELLO:OCTOPAD:<name>:v<version>` handshake over serial. The user-visible device
name can be anything; rename it in **Settings → Device** (USB connection
required).

## Differences from the Linux app

- The **input-link selector** (Auto / Wired / Bluetooth) and its duplicate
  guard are Linux-only for now. On Windows, avoid keeping USB and Bluetooth
  connected at the same time, otherwise a single press can run its action
  twice.

## Configuration location

- Config: `%APPDATA%\OctoPad\config.json`
- Home Assistant credentials: `%APPDATA%\OctoPad\ha_config.json`
- Saved presets: `%APPDATA%\OctoPad\presets\`

## Uninstall

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```

Your configuration in `%APPDATA%\OctoPad` is left untouched.

## License

MIT — see the [LICENSE](../LICENSE) in the repository root.
