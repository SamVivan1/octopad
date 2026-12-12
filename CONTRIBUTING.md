# Contributing to OctoPad

Thanks for your interest in improving OctoPad! This project is a DIY-friendly,
open-source 8-key macropad: an ESP32-C3 firmware plus native desktop apps for
Linux (GTK4 / Libadwaita) and Windows (PySide6 / Qt6).

## Ways to contribute

- **Firmware** (`octopad.ino`) — ESP32-C3 / NimBLE / Arduino.
- **Linux app** (`linux-app/`) — Python 3, GTK4, Libadwaita, bluez D-Bus.
- **Windows app** (`windows-app/`) — Python 3, PySide6, bleak, pycaw.
- **Docs** — README, setup guides, wiring, screenshots.
- **Hardware** — PCB/stripboard layouts, 3D-printed cases.
- **Bug reports & feature requests** — open an issue using the templates.

## Development setup

### Firmware
- Arduino IDE with the ESP32 board package.
- Library: **NimBLE-Arduino** (by h2zero).
- Open `octopad.ino` (the sketch folder must be named `octopad`).
- Target: **ESP32-C3 SuperMini** (or any ESP32-C3).

### Linux app
Distro packages (Debian/Ubuntu):
```bash
sudo apt install python3 python3-gi python3-gi-cairo gir1.2-gtk-4.0 \
     gir1.2-adw-1 python3-serial python3-cryptography esptool
```
Run from source:
```bash
cd linux-app
./run.sh
```

### Windows app
Needs Python 3.10+ on Windows 10/11:
```powershell
cd windows-app
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

## Before you open a pull request

1. **Run the repo checks** — pyflakes + compileall for both apps, the pytest
   suite, and the firmware compile when `arduino-cli` is installed:
   ```bash
   scripts/check.sh
   ```
   Use `scripts/check.sh --no-firmware` to skip the firmware build.
2. **Optional Qt smoke test** — constructs the Windows window, pages and
   dialogs headlessly (this is what CI runs):
   ```bash
   pip install -r windows-app/requirements.txt
   python scripts/smoke_windows.py
   ```
3. For Linux UI changes, make sure the UI still constructs:
   ```bash
   cd linux-app
   python3 -c "import gi; print(gi.__version__)"
   ./run.sh --hidden   # should start in the tray without errors
   ```
4. Keep changes focused; match the existing code style (no new runtime
   dependencies unless discussed in an issue first).
5. Do **not** commit personal data: no Home Assistant URLs/tokens, no personal
   absolute paths, no `*.local.json`.

## Version numbers

Change the version with `scripts/set_version.py X.Y.Z`, never by hand. See
[`docs/RELEASING.md`](docs/RELEASING.md). Coding agents also follow
[`AGENTS.md`](AGENTS.md).

## Commit messages

Short, imperative, and descriptive. English is preferred in code/commits.

## License

By contributing you agree that your contributions are licensed under the
[MIT License](LICENSE).
