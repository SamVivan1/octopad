#!/usr/bin/env python3
"""
OctoPad - Hardware Serial Event Listener & Action Dispatcher
Monitors USB Serial port, parses button clicks, and executes native Ubuntu actions.
"""

import time
import threading
import re
import os
import json
import serial
from typing import Optional, Callable, Dict, Any

from octopad_update.usb import esp_ports, remember_pad
from system_actions import execute_action
import config as config_module
import state

CONFIG_DIR = os.path.expanduser('~/.config/octopad')
CONFIG_FILE = os.path.join(CONFIG_DIR, 'config.json')

EVENT_PATTERN = re.compile(
    r'\[(DESKTOP|HA)\]\s+Button\s+(\d+)\s+->\s+(SINGLE|DOUBLE|HOLD)',
    re.IGNORECASE)

# Host switching replies: HOST:OK:<n> and the host=<n> field of INFO.
HOST_PATTERN = re.compile(r'HOST:OK:(\d+)', re.IGNORECASE)
INFO_HOST_PATTERN = re.compile(r'host=(\d+)', re.IGNORECASE)

# Identity line printed by the firmware: HELLO:OCTOPAD:<device-name>:v<version>
BRAND_TAG = "OCTOPAD"
HELLO_PATTERN = re.compile(
    r'HELLO:([A-Za-z0-9_-]+):([^:\n]*)(?::v?([0-9][0-9A-Za-z._-]*))?',
    re.IGNORECASE)

# How long to wait for a HELLO reply when probing a serial port.
PROBE_TIMEOUT_S = 2.0
# Then a silent device is left alone until it is unplugged or USB reconnects.
PROBE_ATTEMPTS = 3


def parse_event_line(line: str):
    """Parse a single event line (USB serial or BLE) -> dict or None."""
    match = EVENT_PATTERN.search(line)
    if not match:
        return None
    return {
        "mode": match.group(1).lower(),
        "index": int(match.group(2)) - 1,
        "trigger": match.group(3).lower(),
    }


def parse_host_line(line: str) -> Optional[int]:
    """Return the host the pad reports (1-based), from HOST:OK or INFO."""
    match = HOST_PATTERN.search(line)
    if not match:
        match = INFO_HOST_PATTERN.search(line)
    if not match:
        return None
    try:
        return int(match.group(1))
    except (TypeError, ValueError):
        return None


def parse_hello_line(line: str) -> Optional[str]:
    """Return the device name from a firmware identity line, else None.

    The firmware prints/broadcasts ``HELLO:OCTOPAD:<device-name>:v<version>``;
    the brand tag confirms the sender is a genuine OctoPad regardless of the
    user-configured name.
    """
    info = parse_hello(line)
    return info["name"] if info else None


def parse_hello(line: str) -> Optional[Dict[str, str]]:
    """Parse an identity line into ``{"name": ..., "version": ...}``."""
    match = HELLO_PATTERN.search(line)
    if not match or match.group(1).upper() != BRAND_TAG:
        return None
    return {
        "name": match.group(2).strip() or "OctoPad",
        "version": (match.group(3) or "").strip(),
    }


def execute_button_trigger(config: Dict[str, Any],
                           mode: str,
                           button_index: int,
                           trigger_event: str,
                           on_log: Optional[Callable[[str], None]] = None):
    """Run the actions for (mode, button, trigger) from the config.

    Shared by the USB serial listener and the BLE bridge so that the
    cable / Bluetooth always execute actions in the same way.
    `on_log` is called for each action log line (if any).
    """
    mode_key = "desktop" if mode == "desktop" else "ha"
    modes_list = config.get("modes", [])
    active_mode_config = next((m for m in modes_list if m.get("id") == mode_key), None)
    if not active_mode_config:
        return

    buttons = active_mode_config.get("buttons", [])
    if button_index >= len(buttons):
        return

    btn_config = buttons[button_index]
    actions = config_module.actions_list(btn_config.get(trigger_event))

    def _run_actions() -> None:
        for action in actions:
            if not isinstance(action, dict) or action.get("type") in ("none", None):
                continue
            action_type = action.get("type")
            print(f"[DAEMON] Executing action for Button {button_index + 1} "
                  f"({trigger_event}) -> Type: {action_type}")
            ok, reason = execute_action(action_type, action)
            log_msg = (f"[ACTION] B{button_index + 1} ({trigger_event.upper()}): "
                       f"{reason} [{'OK' if ok else 'FAIL'}]")
            print(f"[DAEMON] {log_msg}")
            if on_log is not None:
                on_log(log_msg)

    # Run the sequence off the GTK main loop: BLE events arrive on the main
    # thread and a `delay` action must not freeze the UI.
    threading.Thread(target=_run_actions, daemon=True,
                     name="macropad-actions").start()


def route_event_line(link: str,
                     line: str,
                     config: Dict[str, Any],
                     on_log: Optional[Callable[[str], None]] = None,
                     on_hello: Optional[Callable[[Dict[str, str]], None]] = None):
    """Log one line from a transport, then execute it if the link allows it.

    Shared by both bridges: whatever arrives over USB serial or Bluetooth goes
    through the same link arbitration, so one physical press runs one action.
    Returns the parsed event (or None for non-event lines).
    """
    if on_log is not None:
        on_log(line)

    hello = parse_hello(line)
    if hello is not None:
        if on_hello is not None:
            on_hello(hello)
        return None

    host = parse_host_line(line)
    if host is not None:
        state.set_active_host(host)
        return None

    event = parse_event_line(line)
    if event is None:
        return None
    if not state.allow_button(link, event):
        return event

    execute_button_trigger(config, event["mode"], event["index"],
                           event["trigger"], on_log=on_log)
    return event


class SerialDaemonListener:
    def __init__(self, on_event_callback: Optional[Callable[[str], None]] = None):
        self.port: Optional[str] = None
        self.baudrate: int = 115200
        self.ser: Optional[serial.Serial] = None
        self.running: bool = False
        self.thread: Optional[threading.Thread] = None
        self.on_event_callback = on_event_callback
        self.config: Dict[str, Any] = self.load_config()
        self.last_connected_port: Optional[str] = None
        self.device_name: Optional[str] = None
        self._actions_synced: bool = False
        self._misses: Dict[str, int] = {}

    def load_config(self) -> Dict[str, Any]:
        """Load button-to-action configuration from user's config directory."""
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"[DAEMON] Error reading config file: {e}")
        return config_module.default_config()

    def save_config(self, new_config: Dict[str, Any]) -> bool:
        """Save updated action configuration."""
        os.makedirs(CONFIG_DIR, exist_ok=True)
        try:
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(new_config, f, indent=2)
            self.config = new_config
            print("[DAEMON] Configuration successfully saved to disk.")
            return True
        except Exception as e:
            print(f"[DAEMON] Failed to save config: {e}")
            return False

    @staticmethod
    def list_available_ports():
        """Ports of Espressif USB devices (the pad's chip); nothing else is opened."""
        return sorted(esp_ports())

    def start(self, preferred_port: Optional[str] = None):
        """Start background worker thread."""
        if self.running:
            return
        self.running = True
        self.port = preferred_port
        self._misses.clear()
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()
        print("[DAEMON] Serial background listener started (searching ports)...")

    def stop(self):
        """Stop background worker thread."""
        self.running = False
        if self.ser and self.ser.is_open:
            try:
                self.ser.close()
            except Exception:
                pass
        self.ser = None
        thread = self.thread
        if thread is not None and thread is not threading.current_thread():
            # Wait for the old loop to leave before a later start() reopens the
            # port, otherwise its exception handler can close the new handle.
            thread.join(timeout=2.0)
        self.thread = None
        state.set_serial_status(False, None)

    def send_command(self, command: str, log: bool = True) -> bool:
        """Send a single line of text command to the hardware (used by the UI console)."""
        if not self.ser or not self.ser.is_open:
            print("[DAEMON] [ERROR] Serial not open — command not sent.")
            return False
        try:
            payload = (command.strip() + "\n").encode("utf-8")
            self.ser.write(payload)
            if log and self.on_event_callback:
                self.on_event_callback(f"[TX] {command.strip()}")
            return True
        except Exception as e:
            print(f"[DAEMON] [ERROR] Failed to send command: {e}")
            return False

    def sync_timings(self) -> bool:
        """Push the configured timing parameters to the firmware.

        The firmware treats these as authoritative once received, so the USB/BLE
        behaviour matches what the Settings page shows. Best effort: returns
        False when the port is not open or the values are invalid.
        """
        command = config_module.timing_command(self.config)
        if command is None:
            return False
        return self.send_command(command, log=False)

    def _probe_port(self, port: str) -> Optional[str]:
        """Open `port`, ask the pad to identify itself, and return its name.

        Returns the device name if an OctoPad answered, else None. Uses a short
        timeout so scanning several ports stays quick.
        """
        try:
            probe = serial.Serial(port, self.baudrate, timeout=0.3)
        except Exception:
            return None
        try:
            time.sleep(0.1)
            probe.reset_input_buffer()
            probe.write(b"WHO\n")
            deadline = time.time() + 2.0
            while time.time() < deadline:
                raw = probe.readline()
                if not raw:
                    continue
                line = raw.decode('utf-8', errors='ignore').strip()
                name = parse_hello_line(line)
                if name is not None:
                    return name
        except Exception:
            return None
        finally:
            try:
                probe.close()
            except Exception:
                pass
        return None

    def _pick_port(self, candidates: list) -> Optional[str]:
        """Return the port whose device identifies itself as an OctoPad.

        No reply means no connection, even with a single candidate: other
        Espressif boards share the same USB ID.
        """
        self._misses = {p: n for p, n in self._misses.items() if p in candidates}
        # The last good port goes first; it is still probed, because the
        # system can hand the same name to a different device.
        for port in sorted(candidates, key=lambda p: p != self.last_connected_port):
            if self._misses.get(port, 0) >= PROBE_ATTEMPTS:
                continue
            name = self._probe_port(port)
            if name is not None:
                self.device_name = name
                remember_pad(port, config_module.PAD_ID_FILE)
                message = f'[IDENTIFIED] OctoPad “{name}” on {port}'
                print(f"[DAEMON] {message}")
                if self.on_event_callback:
                    self.on_event_callback(message)
                return port
            self._misses[port] = self._misses.get(port, 0) + 1
        return None

    def _run_loop(self):
        """Continuously listen to serial input and auto-reconnect."""
        while self.running:
            # 1. Connect if not open
            if not self.ser or not self.ser.is_open:
                target_port = self.port
                if not target_port:
                    target_port = self._pick_port(self.list_available_ports())

                if not target_port:
                    state.set_serial_status(False, None)
                    time.sleep(2)
                    continue

                try:
                    self.ser = serial.Serial(target_port, self.baudrate, timeout=1)
                    self.last_connected_port = target_port
                    self._actions_synced = False
                    msg = f"[CONNECTED] Connected to hardware port: {target_port}"
                    print(f"[DAEMON] {msg}")
                    if self.on_event_callback:
                        self.on_event_callback(msg)
                    state.set_serial_status(True, target_port)
                    # Learn/confirm the device name and push the configured
                    # timing parameters (both harmless if already known/set).
                    try:
                        self.ser.write(b"WHO\n")
                        # INFO carries the host slot, so the UI can show which
                        # machine's keymap the pad is currently on.
                        self.ser.write(b"INFO\n")
                    except Exception:
                        pass
                    self.sync_timings()
                except Exception:
                    time.sleep(2)
                    continue

            # 2. Read incoming line
            try:
                raw_line = self.ser.readline()
                if not raw_line:
                    continue
                line = raw_line.decode('utf-8', errors='ignore').strip()
                if not line:
                    continue

                if self.on_event_callback:
                    self.on_event_callback(line)

                # Learn/refresh the device name from its identity line. The line
                # arrives only after a fresh boot, so this is also the safe
                # moment to push the action table (never while the pad boots).
                hello = parse_hello_line(line)
                if hello is not None:
                    self.device_name = hello
                    if not self._actions_synced:
                        self._actions_synced = True
                        state.sync_firmware_actions()
                    continue

                host = parse_host_line(line)
                if host is not None:
                    state.set_active_host(host)
                    continue

                # Parse button click event
                event = parse_event_line(line)
                if event:
                    self._handle_hardware_trigger(event["mode"],
                                                  event["index"],
                                                  event["trigger"])

            except Exception as e:
                print(f"[DAEMON] Serial read exception: {e}")
                state.set_serial_status(False, None)
                if self.ser:
                    try:
                        self.ser.close()
                    except Exception:
                        pass
                self.ser = None
                time.sleep(1)

    def _handle_hardware_trigger(self, mode: str, button_index: int, trigger_event: str):
        """Dispatch action based on active configuration.

        The pad sends every press over both transports, so only the link that
        currently owns the buttons may execute (and a repeated fingerprint is
        ignored). See link_manager.LinkManager.
        """
        event = {"mode": mode, "index": button_index, "trigger": trigger_event}
        if not state.allow_button("wired", event):
            return
        execute_button_trigger(self.config, mode, button_index, trigger_event,
                               on_log=self.on_event_callback)
