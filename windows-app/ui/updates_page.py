#!/usr/bin/env python3
"""OctoPad - Updates page."""

import html
from typing import Any

from PySide6.QtWidgets import QGroupBox, QLabel, QProgressBar, QWidget

import state
import updater
import version as version_module
from octopad_update import view
from ui import util


class UpdatesPage(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        self.app_updates = updater.install_mode() == "installed"
        layout = util.vbox(12, self)

        app_group = QGroupBox("Application")
        app_layout = util.vbox(8, app_group)
        app_layout.addWidget(util.label("OctoPad " + version_module.app_version()))
        self.app_label = util.label("", wrap=True)
        app_layout.addWidget(self.app_label)
        self.app_button = util.button("Update app")
        self.app_button.clicked.connect(lambda: self._run("install_app"))
        app_layout.addWidget(self.app_button)
        layout.addWidget(app_group)

        pad_group = QGroupBox("Firmware")
        pad_layout = util.vbox(8, pad_group)
        pad_layout.addWidget(util.hint(
            "Pads on firmware 2.8.0 or older need one update over USB; "
            "later updates can be wireless."))
        self.pad_label = util.label("", wrap=True)
        pad_layout.addWidget(self.pad_label)
        row = util.hbox(8)
        self.ble_button = util.button("Update firmware")
        self.ble_button.clicked.connect(lambda: self._run("install_firmware", "ble"))
        self.usb_button = util.button("Update via USB")
        self.usb_button.clicked.connect(lambda: self._run("install_firmware", "usb"))
        row.addWidget(self.ble_button)
        row.addWidget(self.usb_button)
        row.addStretch(1)
        pad_layout.addLayout(row)
        layout.addWidget(pad_group)

        self.status_label = util.label("", wrap=True)
        layout.addWidget(self.status_label)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Update progress")
        layout.addWidget(self.progress)
        row = util.hbox(8)
        self.check_button = util.button("Check now")
        self.check_button.clicked.connect(lambda: self._run("check", True))
        self.cancel_button = util.button("Cancel")
        self.cancel_button.clicked.connect(self._cancel)
        self.notes_label = QLabel()
        self.notes_label.setOpenExternalLinks(True)
        for widget in (self.check_button, self.cancel_button, self.notes_label):
            row.addWidget(widget)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(1)

        state.subscribe(self._on_state_event)
        self._render()

    def _run(self, operation: str, *args: Any) -> None:
        controller = state.updater
        if controller is not None:
            controller.run(getattr(controller, operation), *args)

    def _cancel(self) -> None:
        if state.updater is not None:
            state.updater.cancel()

    def _on_state_event(self, event: str, **_data: Any) -> None:
        if event in ("update-changed", "serial-status-changed", "ble-status-changed",
                     "device-info-changed"):
            self._render()

    def _render(self) -> None:
        manifest = getattr(state.updater, "manifest", None)
        usable = view.buttons(
            phase=state.update_phase, app_version=state.update_app_version,
            firmware_version=state.update_firmware_version,
            pad_version=state.firmware_version, app_updates=self.app_updates,
            has_firmware=bool(manifest and manifest.firmware))
        available = (f"Version {state.update_app_version} is available"
                     if state.update_app_version else "No newer version found")
        if not self.app_updates:
            available += (". This copy updates manually: install OctoPad with the "
                          "setup .exe to update from inside the app.")
        self.app_label.setText(available)
        pad = state.firmware_version
        latest = (f"Version {state.update_firmware_version} is available"
                  if state.update_firmware_version else "No newer version found")
        self.pad_label.setText(
            (f"Pad firmware {pad}. " if pad else "Pad not detected. ") + latest)
        for button, key in ((self.app_button, "app"), (self.ble_button, "ble"),
                            (self.usb_button, "usb"), (self.check_button, "check")):
            button.setEnabled(usable[key])
        self.cancel_button.setVisible(usable["cancel"])
        self.status_label.setText(state.update_message)
        self.progress.setVisible(usable["cancel"])
        self.progress.setValue(int(state.update_progress * 100))
        url = state.update_notes_url
        self.notes_label.setText(
            f'<a href="{html.escape(url)}">Release notes</a>' if url else "")
