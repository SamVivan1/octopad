#!/usr/bin/env python3
"""
OctoPad - Button configuration (default, preset, load/save).

Single source of truth for the native GTK4 application:
~/.config/octopad/config.json
"""

import copy
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

CONFIG_DIR = os.path.expanduser("~/.config/octopad")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
PRESET_DIR = os.path.join(CONFIG_DIR, "presets")
# USB serial number of the last identified pad; limits USB flashing to it.
PAD_ID_FILE = os.path.join(CONFIG_DIR, "pad_usb_serial")

# Schema version of the stored configuration (independent of the product
# version). Bump it whenever the on-disk shape changes and add the matching
# upgrade step to migrate_config().
CURRENT_SCHEMA_VERSION = 3

# Which transport may drive actions. "auto" prefers the cable (see link_manager.py).
INPUT_LINKS = ("auto", "wired", "bluetooth")

# Physical pinout for buttons B1..B8 (same as octopad.ino)
PINOUT = [20, 9, 2, 1, 21, 10, 3, 0]

# Default timing-engine values, shared by the config and the firmware sync.
DEFAULT_TIMINGS: Dict[str, int] = {
    "debounceMs": 25,
    "clickTimeoutMs": 250,
    "holdTimeoutMs": 450,
}


def timing_command(config: Dict[str, Any]) -> Optional[str]:
    """Format the firmware ``TIMING`` command, or None when values are invalid.

    Both transports (USB serial and BLE) use this so the pad always receives an
    identical command built from a single source of truth.
    """
    try:
        debounce = int(config.get("debounceMs", DEFAULT_TIMINGS["debounceMs"]))
        click = int(config.get("clickTimeoutMs", DEFAULT_TIMINGS["clickTimeoutMs"]))
        hold = int(config.get("holdTimeoutMs", DEFAULT_TIMINGS["holdTimeoutMs"]))
    except (TypeError, ValueError):
        return None
    return f"TIMING:{debounce},{click},{hold}"

TRIGGERS: List[Tuple[str, str]] = [
    ("single", "Single Click (1x)"),
    ("double", "Double Click (2x)"),
    ("hold", "Hold / Long Press"),
]

ACTION_TYPES: List[Tuple[str, str]] = [
    ("none", "None / Off"),
    ("shortcut", "Keyboard Shortcut"),
    ("text", "Text / Auto String"),
    ("media", "Media Control"),
    ("audio_output", "Audio Output (Switch)"),
    ("launch_app", "Launch Application"),
    ("system_action", "System Action (Preset)"),
    ("bash_script", "Bash Script"),
    ("home_assistant", "Home Assistant (Native)"),
    ("ha_webhook", "HA Webhook"),
    ("delay", "Delay / Wait"),
    ("mode_toggle", "Toggle Mode (Layer)"),
    ("host_switch", "Switch Host"),
]

MODIFIERS = ["ctrl", "alt", "shift", "super"]

KEY_GROUPS: List[Tuple[str, List[str]]] = [
    ("Alphabet", list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")),
    ("Numbers", list("0123456789")),
    ("Function Keys", [f"F{i}" for i in range(1, 25)]),
    ("Navigation and Control", [
        "ENTER", "ESC", "BACKSPACE", "TAB", "SPACE", "UP", "DOWN", "LEFT",
        "RIGHT", "HOME", "END", "PAGE_UP", "PAGE_DOWN", "DELETE",
    ]),
]

MEDIA_ACTIONS: List[Tuple[str, str]] = [
    ("MUTE", "Mute / Unmute"),
    ("VOL_UP", "Volume Up (+)"),
    ("VOL_DOWN", "Volume Down (-)"),
    ("PLAY_PAUSE", "Play / Pause"),
    ("NEXT_TRACK", "Next Track"),
    ("PREV_TRACK", "Previous Track"),
]

MEDIA_ACTION_LABEL: Dict[str, str] = dict(MEDIA_ACTIONS)

# Hardware button labels (B1..B8)
DEFAULT_LABELS = [
    "Mode / Passcode",
    "Terminal",
    "Screenshot",
    "Mute Mic",
    "Vol Up",
    "Vol Down",
    "Lock Screen",
    "Macro 7",
]

HA_KEY_LABELS = [f"HA Key {i + 1}" for i in range(7)]


def default_action(action_type: str) -> Dict[str, Any]:
    """Default action for a type — with no hardcoded data (e.g. HA entity)."""
    if action_type == "shortcut":
        return {"type": "shortcut", "modifiers": ["ctrl", "alt", "shift"], "key": "A"}
    if action_type == "text":
        return {"type": "text", "text": "Hello World"}
    if action_type == "media":
        return {"type": "media", "mediaKey": "VOL_UP"}
    if action_type == "audio_output":
        # User picks the devices to cycle through via the output picker.
        return {"type": "audio_output", "sinks": []}
    if action_type == "launch_app":
        return {"type": "launch_app", "desktopId": "code.desktop", "appName": "Visual Studio Code"}
    if action_type == "system_action":
        return {"type": "system_action", "presetId": "mic_toggle_mute",
                "presetName": "Toggle Microphone Mute"}
    if action_type == "bash_script":
        return {"type": "bash_script", "script": 'notify-send "OctoPad" "Action!"'}
    if action_type == "home_assistant":
        # No built-in entity: the user selects one via the Entity Picker.
        return {"type": "home_assistant", "domain": "", "service": "",
                "entityId": "", "friendlyName": ""}
    if action_type == "ha_webhook":
        return {"type": "ha_webhook", "url": ""}
    if action_type == "delay":
        return {"type": "delay", "seconds": 0.5}
    if action_type == "mode_toggle":
        return {"type": "mode_toggle"}
    if action_type == "host_switch":
        return {"type": "host_switch", "host": "next"}
    return {"type": "none"}


def _button(index: int, label: str, single: Dict[str, Any],
            double: Dict[str, Any] | None = None,
            hold: Dict[str, Any] | None = None) -> Dict[str, Any]:
    return {
        "index": index,
        "pin": PINOUT[index],
        "label": label,
        "single": single,
        "double": double or {"type": "none"},
        "hold": hold or {"type": "none"},
    }


def default_config() -> Dict[str, Any]:
    """Default configuration. HA mode intentionally has no entities — the user picks them."""
    desktop_buttons = [
        _button(0, DEFAULT_LABELS[0], {"type": "mode_toggle"}),
        _button(1, DEFAULT_LABELS[1], {"type": "system_action", "presetId": "open_terminal",
                                       "presetName": "Open New Terminal"}),
        _button(2, DEFAULT_LABELS[2], {"type": "system_action", "presetId": "screenshot_interactive",
                                       "presetName": "Interactive Screenshot (Area)"}),
        _button(3, DEFAULT_LABELS[3], {"type": "system_action", "presetId": "mic_toggle_mute",
                                       "presetName": "Toggle Microphone Mute"}),
        _button(4, DEFAULT_LABELS[4], {"type": "system_action", "presetId": "volume_up_5",
                                       "presetName": "Volume Up (+5%)"}),
        _button(5, DEFAULT_LABELS[5], {"type": "system_action", "presetId": "volume_down_5",
                                       "presetName": "Volume Down (-5%)"}),
        _button(6, DEFAULT_LABELS[6], {"type": "system_action", "presetId": "lock_screen",
                                       "presetName": "Lock Ubuntu Session"}),
        _button(7, DEFAULT_LABELS[7],
                {"type": "shortcut", "modifiers": ["ctrl", "alt", "shift"], "key": "8"},
                {"type": "shortcut", "modifiers": ["ctrl", "alt", "shift"], "key": "U"},
                {"type": "shortcut", "modifiers": ["ctrl", "alt", "shift"], "key": "J"}),
    ]
    ha_buttons = [
        _button(0, DEFAULT_LABELS[0], {"type": "mode_toggle"}),
    ]
    for i, label in enumerate(HA_KEY_LABELS):
        ha_buttons.append(_button(i + 1, label, default_action("home_assistant")))

    return {
        "schemaVersion": CURRENT_SCHEMA_VERSION,
        "device": "OctoPad",
        "inputLink": "auto",
        # Which of the pad's two keymaps this machine owns (0 = Host 1).
        # Machine-local: it is kept out of imported/exported profiles.
        "hostSlot": 0,
        **DEFAULT_TIMINGS,
        "activeModeIndex": 0,
        "modes": [
            {"id": "desktop", "name": "Desktop Mode", "ledState": True, "buttons": desktop_buttons},
            {"id": "ha", "name": "Home Assistant Mode", "ledState": False, "buttons": ha_buttons},
        ],
    }


# --- Standalone (firmware HID) action table --------------------------------
# The pad can run actions itself when the application is not connected. Each
# host (up to two, one per paired machine) has its own Desktop/HA layers. The
# trigger slot is packed into one line:
#   ACT2:<host>,<mode>,<button>,<trigger>,<type>,<modifiers>,<key>,<text-hex>
# Host 0-1, mode 0=Desktop 1=HA, button 0-7, trigger 0=single 1=double 2=hold.
# Firmware 2.8+ also accepts the legacy ACT:<mode>,... form, which writes to
# the host the pad is currently on.
FIRMWARE_TEXT_MAX = 64
HOST_SLOT_COUNT = 2

FIRMWARE_ACTION_NONE = 0
FIRMWARE_ACTION_TEXT = 1
FIRMWARE_ACTION_SHORTCUT = 2
FIRMWARE_ACTION_VOLUME_UP = 3
FIRMWARE_ACTION_VOLUME_DOWN = 4
FIRMWARE_ACTION_VOLUME_MUTE = 5
FIRMWARE_ACTION_SCREENSHOT = 6
FIRMWARE_ACTION_LOCK = 7
FIRMWARE_ACTION_TERMINAL = 8
FIRMWARE_ACTION_APP_ONLY = 9
FIRMWARE_ACTION_HOME_ASSISTANT = 10
FIRMWARE_ACTION_MEDIA_PLAY = 11
FIRMWARE_ACTION_MEDIA_NEXT = 12
FIRMWARE_ACTION_MEDIA_PREV = 13
FIRMWARE_ACTION_HOST_SWITCH = 14
FIRMWARE_ACTION_SCREENSHOT_WIN = 15
FIRMWARE_ACTION_TERMINAL_WIN = 16

HOST_SWITCH_NEXT = 0xFF

FIRMWARE_PRESETS: Dict[str, int] = {
    "volume_up_5": FIRMWARE_ACTION_VOLUME_UP,
    "volume_down_5": FIRMWARE_ACTION_VOLUME_DOWN,
    "volume_toggle_mute": FIRMWARE_ACTION_VOLUME_MUTE,
    "screenshot_interactive": FIRMWARE_ACTION_SCREENSHOT,
    "lock_screen": FIRMWARE_ACTION_LOCK,
    "open_terminal": FIRMWARE_ACTION_TERMINAL,
    "media_play_pause": FIRMWARE_ACTION_MEDIA_PLAY,
    "media_next": FIRMWARE_ACTION_MEDIA_NEXT,
    "media_prev": FIRMWARE_ACTION_MEDIA_PREV,
}

FIRMWARE_MEDIA: Dict[str, int] = {
    "MUTE": FIRMWARE_ACTION_VOLUME_MUTE,
    "VOL_UP": FIRMWARE_ACTION_VOLUME_UP,
    "VOL_DOWN": FIRMWARE_ACTION_VOLUME_DOWN,
    "PLAY_PAUSE": FIRMWARE_ACTION_MEDIA_PLAY,
    "NEXT_TRACK": FIRMWARE_ACTION_MEDIA_NEXT,
    "PREV_TRACK": FIRMWARE_ACTION_MEDIA_PREV,
}

# USB HID modifier bits (they match the report byte).
FIRMWARE_MODIFIERS: Dict[str, int] = {
    "ctrl": 0x01, "shift": 0x02, "alt": 0x04, "super": 0x08,
}

# USB HID keyboard usage page codes, keyed by the editor's key names.
FIRMWARE_NAMED_KEYS: Dict[str, int] = {
    "ENTER": 0x28, "ESC": 0x29, "BACKSPACE": 0x2A, "TAB": 0x2B,
    "SPACE": 0x2C, "UP": 0x52, "DOWN": 0x51, "LEFT": 0x50,
    "RIGHT": 0x4F, "HOME": 0x4A, "END": 0x4D, "PAGE_UP": 0x4B,
    "PAGE_DOWN": 0x4E, "DELETE": 0x4C,
}


def firmware_keycode(key: Any) -> Optional[int]:
    """HID usage code for a key name from the editor, or None."""
    name = str(key or "").strip().upper()
    if len(name) == 1 and "A" <= name <= "Z":
        return 0x04 + ord(name) - ord("A")
    if len(name) == 1 and "1" <= name <= "9":
        return 0x1E + int(name) - 1
    if name == "0":
        return 0x27
    if name.startswith("F") and name[1:].isdigit():
        number = int(name[1:])
        if 1 <= number <= 12:
            return 0x3A + number - 1
        if 13 <= number <= 24:
            return 0x68 + number - 13
    return FIRMWARE_NAMED_KEYS.get(name)


def encode_firmware_action(action: Any) -> Tuple[int, int, int, str]:
    """Pack one action into (type, modifiers, key, text-hex) for the pad."""
    if not isinstance(action, dict):
        return (FIRMWARE_ACTION_NONE, 0, 0, "")
    kind = action.get("type")
    if kind in (None, "none", "mode_toggle"):
        # mode_toggle is executed by the firmware itself (LED/layer).
        return (FIRMWARE_ACTION_NONE, 0, 0, "")
    if kind == "host_switch":
        # The firmware performs the switch; the target lives in the key field.
        try:
            target = int(action.get("host"))
        except (TypeError, ValueError):
            target = HOST_SWITCH_NEXT
        if target not in range(HOST_SLOT_COUNT):
            target = HOST_SWITCH_NEXT
        return (FIRMWARE_ACTION_HOST_SWITCH, 0, target, "")
    if kind == "text":
        text = action.get("text") or ""
        if not text:
            return (FIRMWARE_ACTION_NONE, 0, 0, "")
        if len(text) > FIRMWARE_TEXT_MAX or any(ord(char) > 127 for char in text):
            # Too long or non-ASCII: only the application can type it.
            return (FIRMWARE_ACTION_APP_ONLY, 0, 0, "")
        return (FIRMWARE_ACTION_TEXT, 0, 0, text.encode("ascii").hex())
    if kind == "shortcut":
        keycode = firmware_keycode(action.get("key"))
        if keycode is None:
            return (FIRMWARE_ACTION_APP_ONLY, 0, 0, "")
        modifiers = 0
        for name in action.get("modifiers") or []:
            modifiers |= FIRMWARE_MODIFIERS.get(str(name).lower(), 0)
        return (FIRMWARE_ACTION_SHORTCUT, modifiers, keycode, "")
    if kind == "system_action":
        preset = str(action.get("presetId") or "")
        return (FIRMWARE_PRESETS.get(preset, FIRMWARE_ACTION_APP_ONLY), 0, 0, "")
    if kind == "media":
        media = str(action.get("mediaKey") or "").upper()
        return (FIRMWARE_MEDIA.get(media, FIRMWARE_ACTION_APP_ONLY), 0, 0, "")
    if kind == "home_assistant":
        return (FIRMWARE_ACTION_HOME_ASSISTANT, 0, 0, "")
    # launch_app, command, delay, sequences... need the application.
    return (FIRMWARE_ACTION_APP_ONLY, 0, 0, "")


def host_slot(config: Dict[str, Any]) -> int:
    """Which keymap on the pad this machine owns (0 or 1)."""
    try:
        slot = int((config or {}).get("hostSlot", 0))
    except (TypeError, ValueError):
        slot = 0
    return 1 if slot > 0 else 0


def firmware_action(host: int, mode: int, button: int, trigger: int,
                    raw_action: Any) -> str:
    """One ACT2: line for a host's trigger slot (a slot may hold a sequence)."""
    actions = actions_list(raw_action)
    if not actions:
        kind, modifiers, keycode, text_hex = FIRMWARE_ACTION_NONE, 0, 0, ""
    elif len(actions) > 1:
        # A multi-step sequence cannot be replayed by the firmware.
        kind, modifiers, keycode, text_hex = FIRMWARE_ACTION_APP_ONLY, 0, 0, ""
    else:
        kind, modifiers, keycode, text_hex = encode_firmware_action(actions[0])
    return (f"ACT2:{host},{mode},{button},{trigger},{kind},{modifiers},"
            f"{keycode},{text_hex}")


def firmware_actions(config: Dict[str, Any]) -> List[str]:
    """Full sync payload for this machine's keymap: clear, slots, commit."""
    host = host_slot(config)
    lines = [f"ACTCLR:{host}"]
    modes = config.get("modes") or []
    for mode_index in range(2):
        mode = modes[mode_index] if mode_index < len(modes) else {}
        buttons = (mode or {}).get("buttons") or []
        for button_index in range(len(PINOUT)):
            button = buttons[button_index] if button_index < len(buttons) else {}
            for trigger_index, trigger in enumerate(("single", "double", "hold")):
                lines.append(firmware_action(
                    host, mode_index, button_index, trigger_index,
                    (button or {}).get(trigger)))
    lines.append("ACTSAVE")
    return lines


def apply_preset(key: str) -> Dict[str, Any]:
    """Build a configuration from a built-in preset ('default' | 'productivity' | 'media')."""
    config = default_config()
    if key == "productivity":
        btns = config["modes"][0]["buttons"]
        btns[1]["label"] = "Terminal"
        btns[1]["single"] = {"type": "system_action", "presetId": "open_terminal",
                             "presetName": "Open New Terminal"}
        btns[2]["label"] = "Screenshot"
        btns[2]["single"] = {"type": "system_action", "presetId": "screenshot_interactive",
                             "presetName": "Interactive Screenshot (Area)"}
        btns[3]["label"] = "Lock Screen"
        btns[3]["single"] = {"type": "system_action", "presetId": "lock_screen",
                             "presetName": "Lock Ubuntu Session"}
        btns[4]["label"] = "VS Code"
        btns[4]["single"] = {"type": "launch_app", "desktopId": "code.desktop",
                             "appName": "Visual Studio Code"}
    elif key == "media":
        btns = config["modes"][0]["buttons"]
        btns[1]["label"] = "Play / Pause"
        btns[1]["single"] = {"type": "media", "mediaKey": "PLAY_PAUSE"}
        btns[2]["label"] = "Vol Down"
        btns[2]["single"] = {"type": "system_action", "presetId": "volume_down_5",
                             "presetName": "Volume Down (-5%)"}
        btns[3]["label"] = "Vol Up"
        btns[3]["single"] = {"type": "system_action", "presetId": "volume_up_5",
                             "presetName": "Volume Up (+5%)"}
        btns[4]["label"] = "Mute"
        btns[4]["single"] = {"type": "system_action", "presetId": "volume_toggle_mute",
                             "presetName": "Toggle Speaker Mute"}
    return config


PRESET_ITEMS: List[Tuple[str, str, str]] = [
    ("default", "Default (Desktop and Native HA)",
     "Factory default: system buttons + empty HA slots to fill in yourself."),
    ("productivity", "Ubuntu Productivity",
     "Terminal, screenshot, lock screen, and the VS Code launcher."),
    ("media", "Media and Streaming",
     "Play/pause, volume, and mute for music control."),
]


def actions_list(raw: Any) -> List[Dict[str, Any]]:
    """Normalize a trigger slot into a list of actions.

    A single trigger may now hold multiple actions (legacy dicts still accepted).
    """
    if isinstance(raw, dict):
        return [raw]
    if isinstance(raw, list):
        return [action for action in raw if isinstance(action, dict)]
    return []


def _merge_button(base: Dict[str, Any], template: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(template)
    merged.update({k: v for k, v in base.items() if k in ("index", "pin", "label")})
    for trig in ("single", "double", "hold"):
        action = base.get(trig)
        if isinstance(action, list):
            clean = [a for a in action if isinstance(a, dict)]
            merged[trig] = clean or [{"type": "none"}]
        elif isinstance(action, dict) and action.get("type"):
            merged[trig] = action
        else:
            merged[trig] = template.get(trig, {"type": "none"})
    return merged


def normalize_config(data: Any) -> Tuple[bool, str]:
    """Validate the structure of an imported profile. Returns (ok, message)."""
    if not isinstance(data, dict):
        return False, "Not a JSON object."
    modes = data.get("modes")
    if not isinstance(modes, list) or len(modes) < 2:
        return False, "Invalid 'modes' field (2 modes required)."
    for mode in modes:
        if not isinstance(mode, dict) or not isinstance(mode.get("buttons"), list):
            return False, "Invalid 'modes[].buttons' structure."
        for button in mode["buttons"]:
            if not isinstance(button, dict):
                return False, "Invalid button entry."
            for trig in ("single", "double", "hold"):
                action = button.get(trig)
                if action is None:
                    continue
                if isinstance(action, dict):
                    continue
                if (isinstance(action, list)
                        and all(isinstance(a, dict) for a in action)):
                    continue
                return False, f"Action '{trig}' is invalid."
    return True, "OK"


def migrate_config(data: Dict[str, Any]) -> Dict[str, Any]:
    """Upgrade a configuration dict to the current schema (in memory).

    Migrations are applied in order based on the stored ``schemaVersion`` so an
    old profile keeps working after a format change. New steps should append a
    branch below and bump CURRENT_SCHEMA_VERSION.
    """
    if not isinstance(data, dict):
        return data
    try:
        version = int(data.get("schemaVersion", 0))
    except (TypeError, ValueError):
        version = 0

    if version < 1:
        # Schema 0 = pre-versioning profiles: nothing structural to change yet,
        # the loading code already fills in any missing default fields.
        version = 1

    if version < 2:
        # Schema 2: the product version is no longer stored in the profile (the
        # single source is the VERSION file) and the input-link preference
        # arrived. Unknown values fall back to auto below.
        data.pop("version", None)

    if version < 3:
        # Schema 3: each machine owns one of the pad's two keymaps.
        data.setdefault("hostSlot", 0)

    data["schemaVersion"] = CURRENT_SCHEMA_VERSION
    if data.get("inputLink") not in INPUT_LINKS:
        data["inputLink"] = "auto"
    data["hostSlot"] = host_slot(data)
    return data


def load_config() -> Dict[str, Any]:
    """Load the user configuration, filling in any missing default fields."""
    config = default_config()
    if not os.path.exists(CONFIG_FILE):
        return config
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as handle:
            stored = json.load(handle)
    except Exception as exc:
        print(f"[CONFIG] Failed to read {CONFIG_FILE}: {exc}")
        return config
    if not isinstance(stored, dict):
        return config

    for key in ("schemaVersion", "device", "inputLink", "hostSlot", "debounceMs",
                "clickTimeoutMs", "holdTimeoutMs", "activeModeIndex",
                "activePreset"):
        if key in stored:
            config[key] = stored[key]
    if config.get("inputLink") not in INPUT_LINKS:
        config["inputLink"] = "auto"

    stored_modes = stored.get("modes")
    if isinstance(stored_modes, list) and len(stored_modes) >= 2:
        for slot, stored_mode in enumerate(stored_modes[:2]):
            if not isinstance(stored_mode, dict):
                continue
            mode = config["modes"][slot]
            for key in ("id", "name", "ledState"):
                if key in stored_mode:
                    mode[key] = stored_mode[key]
            stored_buttons = stored_mode.get("buttons")
            if isinstance(stored_buttons, list):
                buttons = []
                for index in range(8):
                    template = mode["buttons"][index]
                    raw = stored_buttons[index] if index < len(stored_buttons) else None
                    if isinstance(raw, dict):
                        buttons.append(_merge_button(raw, template))
                    else:
                        buttons.append(copy.deepcopy(template))
                mode["buttons"] = buttons
    return migrate_config(config)


def save_config(config: Dict[str, Any]) -> bool:
    """Save the configuration to disk (used by the listener & next application run)."""
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2, ensure_ascii=False)
        return True
    except Exception as exc:
        print(f"[CONFIG] Failed to write {CONFIG_FILE}: {exc}")
        return False


def get_button(config: Dict[str, Any], mode_index: int, index: int) -> Dict[str, Any]:
    return config["modes"][mode_index]["buttons"][index]


# ---------------------------------------------------------------------------
# User presets (configuration snapshots that can be created/overwritten from the UI)
# ---------------------------------------------------------------------------
def preset_slug(name: str) -> str:
    """Build a safe slug for a preset name (used as the file name)."""
    cleaned = "".join(
        ch if (ch.isalnum() or ch in " _-") else "-"
        for ch in name.strip().lower()
    )
    slug = re.sub(r"[-_ ]+", "-", cleaned).strip("-")
    return slug or "preset"


def list_presets() -> List[str]:
    """Names of saved user presets (alphabetical order)."""
    if not os.path.isdir(PRESET_DIR):
        return []
    names = []
    for filename in sorted(os.listdir(PRESET_DIR)):
        if filename.endswith(".json"):
            names.append(os.path.splitext(filename)[0])
    return names


def preset_file(name: str) -> str:
    return os.path.join(PRESET_DIR, f"{preset_slug(name)}.json")


def save_preset(name: str, data: Dict[str, Any]) -> bool:
    """Save a preset snapshot to the user preset directory."""
    try:
        os.makedirs(PRESET_DIR, exist_ok=True)
        with open(preset_file(name), "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
        return True
    except Exception as exc:
        print(f"[CONFIG] Failed to write preset '{name}': {exc}")
        return False


def load_preset(name: str) -> Optional[Dict[str, Any]]:
    """Load a user preset snapshot; None if it does not exist."""
    try:
        with open(preset_file(name), "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception as exc:
        print(f"[CONFIG] Failed to read preset '{name}': {exc}")
        return None
    return data if isinstance(data, dict) else None


def delete_preset(name: str) -> bool:
    """Delete a preset file. Returns False if it did not exist."""
    try:
        path = preset_file(name)
        if os.path.exists(path):
            os.remove(path)
            return True
        return False
    except Exception as exc:
        print(f"[CONFIG] Failed to delete preset '{name}': {exc}")
        return False


def action_summary(action: Any) -> str:
    """Short summary for a chip/in the inspector (single action or list)."""
    actions = actions_list(action)
    if not actions:
        return "None"
    if len(actions) == 1:
        return _action_summary_single(actions[0])
    return f"{_action_summary_single(actions[0])} (+{len(actions) - 1})"


def _action_summary_single(action: Dict[str, Any]) -> str:
    """Short summary of a single action."""
    if not isinstance(action, dict):
        return "None"
    kind = action.get("type", "none")
    if kind == "none":
        return "None"
    if kind == "shortcut":
        mods = "+".join(m.upper() for m in action.get("modifiers", []))
        key = action.get("key", "")
        return f"{mods}+{key}" if mods else key
    if kind == "text":
        return f"Text: {action.get('text', '')}"
    if kind == "media":
        return f"Media: {MEDIA_ACTION_LABEL.get(action.get('mediaKey'), action.get('mediaKey'))}"
    if kind == "launch_app":
        return f"App: {action.get('appName') or action.get('desktopId') or '-'}"
    if kind == "system_action":
        return f"System: {action.get('presetName') or action.get('presetId') or '-'}"
    if kind == "bash_script":
        script = (action.get("script") or "").strip().splitlines()
        return f"Script: {script[0] if script else '-'}"
    if kind == "home_assistant":
        name = action.get("friendlyName") or action.get("entityId")
        if not name:
            return "HA: no entity selected yet"
        return f"HA: {name} → {action.get('service', '-')}"
    if kind == "ha_webhook":
        return f"Webhook: {action.get('url') or '-'}"
    if kind == "audio_output":
        sinks = [s for s in (action.get("sinks") or []) if isinstance(s, dict)]
        names = [s.get("description") or s.get("name", "") for s in sinks]
        if not names:
            return "Audio: no output selected"
        return "Audio: " + " → ".join(names)
    if kind == "delay":
        return f"Delay {_format_seconds(action.get('seconds', 0.5))}"
    if kind == "mode_toggle":
        return "Toggle mode layer"
    if kind == "host_switch":
        target = action.get("host")
        try:
            target = int(target)
        except (TypeError, ValueError):
            return "Switch to next host"
        return f"Switch to Host {target + 1}"
    return kind


def _format_seconds(value: Any) -> str:
    """Render a delay in seconds compactly (e.g. 1.5s, 2s, 500ms)."""
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        seconds = 0.0
    if seconds < 1.0:
        return f"{int(round(seconds * 1000))}ms"
    return f"{seconds:g}s"
