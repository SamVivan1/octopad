"""Firmware upload over the pad's OTA GATT service.

``link`` is anything with ``write_control(str)``, ``read_control() -> str`` and
``write_data(bytes)``; the apps implement it over BlueZ and bleak.
"""

import base64
import time

OTA_CTRL_UUID = "6f63746f-7061-4430-8001-000000000004"
OTA_DATA_UUID = "6f63746f-7061-4430-8001-000000000005"

END_TIMEOUT = 120.0
POLL = 0.1


class OtaError(Exception):
    def __init__(self, code: str):
        super().__init__(f"the pad refused the update ({code})")
        self.code = code


class OtaCancelled(OtaError):
    def __init__(self):
        super().__init__("CANCELLED")


class OtaTimeout(OtaError):
    def __init__(self):
        super().__init__("TIMEOUT")


def begin_command(version, size, sha256, key_id, signature: bytes) -> str:
    return " ".join(["BEGIN", str(size), sha256, version, key_id,
                     base64.b64encode(signature).decode()])


def chunk_size(mtu: int) -> int:
    return max(20, min(mtu - 3, 514))


def iter_chunks(path, size, chunk):
    remaining = size
    with open(path, "rb") as handle:
        while remaining:
            block = handle.read(min(chunk, remaining))
            if not block:
                raise OtaError("SIZE")
            remaining -= len(block)
            yield block


def parse_status(text: str):
    head, _, tail = text.partition(":")
    return head, int(tail) if tail.isdigit() else None


def _code(status: str) -> str:
    head, _, tail = status.partition(":")
    return tail if head == "ERR" else status


def _await_commit(link) -> None:
    deadline = time.monotonic() + END_TIMEOUT
    while True:
        try:
            status = link.read_control()
        except Exception:
            # The pad restarts right after committing. The caller confirms the
            # result by checking the version the pad reports next.
            return
        if status == "OK":
            return
        if status.startswith("ERR:") or status == "ABORTED":
            raise OtaError(_code(status))
        if time.monotonic() >= deadline:
            raise OtaTimeout()
        time.sleep(POLL)


def upload(link, asset, path, on_progress=None, cancel=None) -> None:
    link.write_control("MTU")
    head, mtu = parse_status(link.read_control())
    if head != "MTU" or mtu is None:
        raise OtaError("MTU")
    try:
        link.write_control(begin_command(asset.version, asset.size, asset.sha256,
                                         asset.key_id, asset.signature))
        status = link.read_control()
        if status != "READY":
            raise OtaError(_code(status))
        sent = 0
        for block in iter_chunks(path, asset.size, chunk_size(mtu)):
            if cancel is not None and cancel.is_set():
                raise OtaCancelled()
            link.write_data(block)
            sent += len(block)
            if on_progress is not None:
                on_progress(sent, asset.size)
        link.write_control("END")
        _await_commit(link)
    except BaseException:
        try:
            link.write_control("ABORT")
        except Exception:
            pass  # the link is already gone; the pad times out on its own
        raise
