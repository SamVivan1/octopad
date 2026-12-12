"""Which controls on the Updates page are usable (shared by both UIs)."""

BUSY = ("checking", "downloading", "installing")


def buttons(*, phase, app_version, firmware_version, pad_version, app_updates,
            has_firmware) -> dict:
    idle = phase not in BUSY
    return {
        "check": idle,
        "app": idle and bool(app_updates and app_version),
        "ble": idle and bool(firmware_version and pad_version),
        # USB also recovers a pad that no longer reports a version.
        "usb": idle and has_firmware,
        "cancel": phase in ("downloading", "installing"),
    }
