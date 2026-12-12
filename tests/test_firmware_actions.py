"""Compact action payload the pad stores for standalone (HID) use."""

import json

import pytest


@pytest.fixture(params=["linux_config", "windows_config"])
def cfg(request):
    return request.getfixturevalue(request.param)


def test_volume_preset_maps_to_a_consumer_action(cfg):
    action = {"type": "system_action", "presetId": "volume_up_5"}
    assert cfg.firmware_action(0, 0, 4, 0, action) == "ACT2:0,0,4,0,3,0,0,"


def test_volume_down_and_mute_map_to_consumer_actions(cfg):
    assert cfg.firmware_action(0, 0, 5, 0, {"type": "system_action",
                                            "presetId": "volume_down_5"}) \
        == "ACT2:0,0,5,0,4,0,0,"
    assert cfg.firmware_action(0, 0, 3, 0, {"type": "system_action",
                                            "presetId": "volume_toggle_mute"}) \
        == "ACT2:0,0,3,0,5,0,0,"


def test_text_is_hex_encoded(cfg):
    assert cfg.firmware_action(0, 0, 0, 2, {"type": "text", "text": "Hi"}) \
        == "ACT2:0,0,0,2,1,0,0,4869"


def test_non_ascii_text_falls_back_to_app_only(cfg):
    action = {"type": "text", "text": "café"}
    assert cfg.firmware_action(0, 0, 0, 2, action) == "ACT2:0,0,0,2,9,0,0,"


def test_text_longer_than_the_firmware_buffer_is_app_only(cfg):
    action = {"type": "text", "text": "x" * (cfg.FIRMWARE_TEXT_MAX + 1)}
    assert cfg.firmware_action(0, 0, 0, 2, action) == "ACT2:0,0,0,2,9,0,0,"


def test_shortcut_maps_modifiers_and_key(cfg):
    action = {"type": "shortcut", "modifiers": ["ctrl", "shift"], "key": "A"}
    assert cfg.firmware_action(0, 0, 1, 0, action) == "ACT2:0,0,1,0,2,3,4,"


def test_super_modifier_maps_to_gui(cfg):
    action = {"type": "shortcut", "modifiers": ["super"], "key": "L"}
    assert cfg.firmware_action(0, 0, 1, 0, action) == "ACT2:0,0,1,0,2,8,15,"


def test_every_editor_key_has_an_hid_code(cfg):
    keys = [key for _group, group_keys in cfg.KEY_GROUPS for key in group_keys]
    for key in keys:
        action = {"type": "shortcut", "modifiers": [], "key": key}
        assert cfg.firmware_action(0, 0, 0, 0, action).split(",")[4] == "2"


def test_unknown_shortcut_key_is_app_only(cfg):
    action = {"type": "shortcut", "modifiers": ["ctrl"], "key": "NOT_A_KEY"}
    assert cfg.firmware_action(0, 0, 0, 0, action) == "ACT2:0,0,0,0,9,0,0,"


def test_system_presets_map_to_hid_actions(cfg):
    cases = {
        "lock_screen": 7,
        "media_play_pause": 11,
        "media_next": 12,
        "media_prev": 13,
    }
    for preset, expected in cases.items():
        action = {"type": "system_action", "presetId": preset}
        assert cfg.firmware_action(0, 0, 0, 0, action).split(",")[4] == str(expected)


def test_screenshot_and_terminal_are_host_specific(linux_config, windows_config):
    # The standalone encoder emits different HID actions per OS because each
    # host has its own action table on the pad.
    for preset, linux_type, windows_type in (
        ("screenshot_interactive", 6, 15),
        ("open_terminal", 8, 16),
    ):
        action = {"type": "system_action", "presetId": preset}
        assert linux_config.firmware_action(0, 0, 0, 0, action).split(",")[4] \
            == str(linux_type)
        assert windows_config.firmware_action(0, 0, 0, 0, action).split(",")[4] \
            == str(windows_type)


def test_mic_mute_falls_back_to_app_only(cfg):
    action = {"type": "system_action", "presetId": "mic_toggle_mute"}
    assert cfg.firmware_action(0, 0, 0, 0, action) == "ACT2:0,0,0,0,9,0,0,"


def test_home_assistant_is_app_only(cfg):
    action = {"type": "home_assistant", "entityId": "light.desk"}
    assert cfg.firmware_action(0, 0, 0, 0, action) == "ACT2:0,0,0,0,10,0,0,"


def test_mode_toggle_is_handled_by_the_firmware_itself(cfg):
    assert cfg.firmware_action(0, 0, 0, 0, {"type": "mode_toggle"}) \
        == "ACT2:0,0,0,0,0,0,0,"


def test_host_switch_action_carries_its_target_in_the_key_field(cfg):
    assert cfg.firmware_action(0, 0, 0, 2, {"type": "host_switch", "host": "next"}) \
        == "ACT2:0,0,0,2,14,0,255,"
    assert cfg.firmware_action(0, 0, 0, 2, {"type": "host_switch", "host": 1}) \
        == "ACT2:0,0,0,2,14,0,1,"


def test_none_and_missing_actions_are_empty(cfg):
    assert cfg.firmware_action(0, 0, 0, 0, {"type": "none"}) == "ACT2:0,0,0,0,0,0,0,"
    assert cfg.firmware_action(0, 0, 0, 0, None) == "ACT2:0,0,0,0,0,0,0,"


def test_unknown_action_type_is_app_only(cfg):
    action = {"type": "delay", "seconds": 1}
    assert cfg.firmware_action(0, 0, 0, 0, action) == "ACT2:0,0,0,0,9,0,0,"


def test_firmware_actions_cover_every_slot_of_the_configured_host(cfg):
    config = cfg.default_config()
    lines = cfg.firmware_actions(config)

    assert lines[0] == "ACTCLR:0"
    assert lines[-1] == "ACTSAVE"
    assert len(lines) == 2 + 2 * 8 * 3
    assert all(line.startswith("ACT2:0,") for line in lines[1:-1])


def test_firmware_actions_target_the_machine_host_slot(cfg):
    config = cfg.default_config()
    config["hostSlot"] = 1
    lines = cfg.firmware_actions(config)

    assert lines[0] == "ACTCLR:1"
    assert all(line.startswith("ACT2:1,") for line in lines[1:-1])


def test_firmware_actions_reflect_the_default_volume_key(cfg):
    lines = cfg.firmware_actions(cfg.default_config())
    # Desktop mode, button 5 (index 4), single click = volume up.
    assert "ACT2:0,0,4,0,3,0,0," in lines


def test_firmware_actions_do_not_contain_a_passcode(cfg):
    lines = cfg.firmware_actions(cfg.default_config())
    assert "031004" not in json.dumps(lines)


def test_media_action_type_maps_to_consumer_types(cfg):
    cases = {
        "MUTE": 5, "VOL_UP": 3, "VOL_DOWN": 4,
        "PLAY_PAUSE": 11, "NEXT_TRACK": 12, "PREV_TRACK": 13,
    }
    for media_key, expected in cases.items():
        action = {"type": "media", "mediaKey": media_key}
        assert cfg.firmware_action(0, 0, 0, 0, action).split(",")[4] == str(expected)


def test_multi_step_sequence_is_app_only(cfg):
    sequence = [
        {"type": "text", "text": "a"},
        {"type": "delay", "seconds": 0.5},
    ]
    assert cfg.firmware_action(0, 0, 0, 0, sequence) == "ACT2:0,0,0,0,9,0,0,"
