# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build definition for the OctoPad Windows application."""

import os

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

# Local modules imported lazily inside functions.
hiddenimports = [
    "config", "state", "platform_actions", "app_scanner", "home_assistant",
    "serial_listener", "ble_bridge", "tray", "updater",
    "ui", "ui.window", "ui.keys_page", "ui.console_page", "ui.profiles_page",
    "ui.settings_page", "ui.action_editor", "ui.app_picker", "ui.audio_picker",
    "ui.ha_dialogs", "ui.util", "ui.updates_page",
    "serial.tools.list_ports",
    "octopad_update", "octopad_update.controller", "octopad_update.download",
    "octopad_update.feed", "octopad_update.keys", "octopad_update.manifest",
    "octopad_update.ota", "octopad_update.semver", "octopad_update.usb", "octopad_update.view",
]

# Third-party packages that load modules dynamically.
for package in ("bleak", "comtypes", "pycaw"):
    try:
        hiddenimports += collect_submodules(package)
    except Exception:  # noqa: BLE001 - package may be optional on some setups
        pass

datas = []
# The version file identifies the build inside the frozen app; a missing one
# means the checkout or the CI stamp step is broken, so fail instead of
# silently shipping an executable that reports the dev fallback. ``SPECPATH``
# is already the directory holding this spec file.
version_file = os.path.normpath(os.path.join(SPECPATH, "..", "VERSION"))
if not os.path.isfile(version_file):
    raise SystemExit(f"missing version file: {version_file}")
datas.append((version_file, "."))
try:
    datas += collect_data_files("comtypes")
except Exception:  # noqa: BLE001
    pass

# USB flashing runs the bundled esptool, including its flasher stub files.
esptool_datas, esptool_binaries, esptool_imports = collect_all("esptool")
datas += esptool_datas
hiddenimports += esptool_imports

icon = "octopad.ico" if os.path.exists("octopad.ico") else None

a = Analysis(
    ["main.py"],
    pathex=[os.path.join(SPECPATH, "..")],  # the shared octopad_update package
    binaries=esptool_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=["rthook_comtypes.py"],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="OctoPad",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX-packed executables trip antivirus heuristics
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon,
)
