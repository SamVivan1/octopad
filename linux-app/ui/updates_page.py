#!/usr/bin/env python3
"""OctoPad - Updates page."""

from typing import Any

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw  # noqa: E402

import state
import updater
import version as version_module
from octopad_update import view
from ui import util


class UpdatesPage(Adw.PreferencesPage):
    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        self.app_updates = updater.install_mode() == "deb"

        app_group = Adw.PreferencesGroup(title="Application")
        self.app_row = Adw.ActionRow(title="OctoPad " + version_module.app_version())
        self.app_button = util.button("Update app", css=["suggested-action"],
                                      on_clicked=lambda _b: self._run("install_app"))
        self.app_button.set_valign(Gtk.Align.CENTER)
        self.app_row.add_suffix(self.app_button)
        app_group.add(self.app_row)
        self.add(app_group)

        pad_group = Adw.PreferencesGroup(
            title="Firmware",
            description="Pads on firmware 2.8.0 or older need one update over USB; "
                        "later updates can be wireless.")
        self.pad_row = Adw.ActionRow()
        self.ble_button = util.button(
            "Update firmware", css=["suggested-action"],
            on_clicked=lambda _b: self._run("install_firmware", "ble"))
        self.usb_button = util.button(
            "Update via USB", on_clicked=lambda _b: self._run("install_firmware", "usb"))
        for widget in (self.ble_button, self.usb_button):
            widget.set_valign(Gtk.Align.CENTER)
            self.pad_row.add_suffix(widget)
        pad_group.add(self.pad_row)
        self.add(pad_group)

        status_group = Adw.PreferencesGroup()
        box = util.vertical(8)
        self.status_label = util.label("", wrap=True)
        self.progress = Gtk.ProgressBar()
        self.progress.update_property([Gtk.AccessibleProperty.LABEL], ["Update progress"])
        row = util.horizontal(8)
        self.check_button = util.button("Check now",
                                        on_clicked=lambda _b: self._run("check", True))
        self.cancel_button = util.button("Cancel", on_clicked=lambda _b: self._cancel())
        self.notes_link = Gtk.LinkButton(label="Release notes")
        for widget in (self.check_button, self.cancel_button, self.notes_link):
            row.append(widget)
        for widget in (self.status_label, self.progress, row):
            box.append(widget)
        status_group.add(box)
        self.add(status_group)

        state.subscribe(self._on_state_event)
        self.connect("destroy", lambda *_: state.unsubscribe(self._on_state_event))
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
        if not self.app_updates:
            self.app_row.set_subtitle("This copy updates via git")
        elif state.update_app_version:
            self.app_row.set_subtitle(f"Version {state.update_app_version} is available")
        else:
            self.app_row.set_subtitle("No newer version found")
        pad = state.firmware_version
        self.pad_row.set_title(f"Pad firmware {pad}" if pad else "Pad not detected")
        self.pad_row.set_subtitle(
            f"Version {state.update_firmware_version} is available"
            if state.update_firmware_version else "No newer version found")
        for button, key in ((self.app_button, "app"), (self.ble_button, "ble"),
                            (self.usb_button, "usb"), (self.check_button, "check")):
            button.set_sensitive(usable[key])
        self.cancel_button.set_visible(usable["cancel"])
        self.status_label.set_text(state.update_message)
        self.progress.set_visible(usable["cancel"])
        self.progress.set_fraction(state.update_progress)
        self.notes_link.set_visible(bool(state.update_notes_url))
        if state.update_notes_url:
            self.notes_link.set_uri(state.update_notes_url)
