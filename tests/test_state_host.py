"""Host slot: which keymap on the pad this machine owns."""

import config as config_module


def test_host_command_is_one_based(linux_state):
    assert linux_state.host_command(0) == "HOST:1"
    assert linux_state.host_command(1) == "HOST:2"
    assert linux_state.host_command(5) == "HOST:2"


def test_switch_host_sends_the_command(linux_state, monkeypatch):
    sent = []

    def fake_send(command, log=True):
        sent.append(command)
        return True

    monkeypatch.setattr(linux_state, "send_device_command", fake_send)
    assert linux_state.switch_host(1) is True
    assert sent == ["HOST:2"]


def test_set_config_keeps_the_machine_host_slot(linux_state):
    original = linux_state.cfg
    try:
        linux_state.cfg = config_module.default_config()
        linux_state.cfg["hostSlot"] = 1
        incoming = config_module.default_config()
        incoming.pop("hostSlot", None)

        linux_state.set_config(incoming)

        assert linux_state.cfg["hostSlot"] == 1

        # An imported profile must not be able to move this machine's slot.
        incoming = config_module.default_config()
        incoming["hostSlot"] = 0
        linux_state.set_config(incoming)
        assert linux_state.cfg["hostSlot"] == 1
    finally:
        linux_state.cfg = original


def test_set_host_slot_persists_without_dirtying_the_profile(linux_state,
                                                             monkeypatch):
    original = linux_state.cfg
    saved = []
    try:
        monkeypatch.setattr("config.load_config", lambda: dict(linux_state.cfg))
        monkeypatch.setattr("config.save_config",
                            lambda data: saved.append(dict(data)) or True)
        linux_state.cfg = config_module.default_config()
        linux_state.cfg["hostSlot"] = 0

        assert linux_state.set_host_slot(1) is True

        assert linux_state.cfg["hostSlot"] == 1
        assert saved and saved[-1]["hostSlot"] == 1
    finally:
        linux_state.cfg = original


def test_host_slot_is_not_part_of_the_profile(linux_state):
    signature = linux_state._config_signature(
        {"hostSlot": 1, "device": "OctoPad"})
    assert "hostSlot" not in signature
    assert signature == {"device": "OctoPad"}
