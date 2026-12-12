import state

from octopad_update import view


def test_update_state_emits_the_new_values_once():
    seen = []

    def listen(event, **data):
        seen.append((event, data))

    state.subscribe(listen)
    try:
        for _ in range(2):
            state.set_update_state("available", "Update ready", app_version="2.9.0",
                                   firmware_version="2.9.0", notes_url="https://x/notes")
    finally:
        state.unsubscribe(listen)
    assert [event for event, _ in seen] == ["update-changed"]
    assert seen[0][1]["app_version"] == "2.9.0"
    assert state.update_phase == "available"


def _buttons(**overrides):
    args = dict(phase="available", app_version="2.9.0", firmware_version="2.9.0",
                pad_version="2.8.0", app_updates=True, has_firmware=True)
    args.update(overrides)
    return view.buttons(**args)


def test_buttons_follow_what_can_be_installed():
    assert _buttons() == {"check": True, "app": True, "ble": True, "usb": True,
                          "cancel": False}
    assert not _buttons(app_updates=False)["app"]
    assert not _buttons(app_version=None)["app"]
    # A silent pad can still be recovered over USB, but not updated wirelessly.
    silent = _buttons(pad_version=None)
    assert not silent["ble"] and silent["usb"]
    assert not _buttons(has_firmware=False)["usb"]


def test_nothing_starts_while_busy():
    assert _buttons(phase="downloading") == {"check": False, "app": False, "ble": False,
                                             "usb": False, "cancel": True}
