import hashlib
import threading
from types import SimpleNamespace

import pytest

from octopad_update import ota


class FakeLink:
    def __init__(self, end="OK", mtu=247, begin="READY", fail_write=False, fail_end_read=False):
        self.end, self.mtu, self.begin = end, mtu, begin
        self.fail_write, self.fail_end_read = fail_write, fail_end_read
        self.control, self.data, self.status = [], [], ""

    def write_control(self, text):
        self.control.append(text)
        if text == "MTU":
            self.status = "MTU:%d" % self.mtu
        elif text.startswith("BEGIN "):
            self.status = self.begin
        elif text == "END":
            self.status = self.end
        elif text == "ABORT":
            self.status = "ABORTED"

    def read_control(self):
        if self.fail_end_read and self.control[-1] == "END":
            raise OSError("disconnected")
        return self.status

    def write_data(self, chunk):
        if self.fail_write:
            raise OSError("link lost")
        self.data.append(chunk)


def _asset(tmp_path, data=b"x" * 5000, size=None):
    path = tmp_path / "fw.bin"
    path.write_bytes(data)
    return SimpleNamespace(version="2.9.1", size=size or len(data),
                           sha256=hashlib.sha256(data).hexdigest(),
                           key_id="fw-2026", signature=b"sig"), str(path)


def test_begin_command_format():
    assert ota.begin_command("2.9.1", 10, "a" * 64, "fw-2026", b"sig") == \
        "BEGIN 10 " + "a" * 64 + " 2.9.1 fw-2026 c2ln"


def test_chunk_size_follows_mtu():
    assert [ota.chunk_size(m) for m in (10, 23, 247, 517, 1000)] == [20, 20, 244, 514, 514]


@pytest.mark.parametrize("text,expected", [
    ("READY", ("READY", None)), ("MTU:517", ("MTU", 517)),
    ("RECV:4096", ("RECV", 4096)), ("OK", ("OK", None)),
    ("ERR:SIG", ("ERR", None)), ("ABORTED", ("ABORTED", None)),
])
def test_parse_status(text, expected):
    assert ota.parse_status(text) == expected


def test_upload_happy_path(tmp_path):
    asset, path = _asset(tmp_path)
    link, progress = FakeLink(), []
    ota.upload(link, asset, path, on_progress=lambda done, total: progress.append(done))
    assert link.control[1].startswith("BEGIN ")
    assert b"".join(link.data) == b"x" * 5000
    assert all(len(chunk) <= 244 for chunk in link.data)
    assert progress[-1] == 5000
    assert "ABORT" not in link.control


@pytest.mark.parametrize("link,code", [
    (FakeLink(end="ERR:SIG"), "SIG"),
    (FakeLink(begin="ERR:VERSION"), "VERSION"),
    (FakeLink(end="ABORTED"), "ABORTED"),
])
def test_upload_reports_the_pad_error(tmp_path, link, code):
    asset, path = _asset(tmp_path)
    with pytest.raises(ota.OtaError) as error:
        ota.upload(link, asset, path)
    assert error.value.code == code


def test_upload_cancel_sends_abort(tmp_path):
    asset, path = _asset(tmp_path)
    cancel = threading.Event()
    cancel.set()
    link = FakeLink()
    with pytest.raises(ota.OtaCancelled):
        ota.upload(link, asset, path, cancel=cancel)
    assert link.control[-1] == "ABORT" and link.data == []


def test_write_failure_aborts_once(tmp_path):
    asset, path = _asset(tmp_path)
    link = FakeLink(fail_write=True)
    with pytest.raises(OSError):
        ota.upload(link, asset, path)
    assert link.control.count("ABORT") == 1


def test_short_file_is_an_error(tmp_path):
    asset, path = _asset(tmp_path, size=6000)
    with pytest.raises(ota.OtaError) as error:
        ota.upload(FakeLink(), asset, path)
    assert error.value.code == "SIZE"


def test_pad_rebooting_before_the_final_read_is_not_an_error(tmp_path):
    asset, path = _asset(tmp_path)
    ota.upload(FakeLink(fail_end_read=True), asset, path)


def test_silent_pad_times_out(tmp_path, monkeypatch):
    monkeypatch.setattr(ota, "END_TIMEOUT", 0.0)
    asset, path = _asset(tmp_path)
    with pytest.raises(ota.OtaTimeout):
        ota.upload(FakeLink(end="RECV:4096"), asset, path)
