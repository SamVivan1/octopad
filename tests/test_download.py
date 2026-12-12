import hashlib
import io
import os
import stat
import threading

import pytest

from octopad_update import download

DATA = b"hello update"
SHA = hashlib.sha256(DATA).hexdigest()


def _opener(data):
    return lambda url, timeout: io.BytesIO(data)


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def test_verifies_and_returns_path(tmp_path):
    seen = []
    path = download.download_verified(
        "https://x/OctoPad-Setup-2.9.0.exe", SHA, len(DATA), dest_dir=str(tmp_path),
        opener=_opener(DATA), on_progress=lambda done, total: seen.append((done, total)))
    assert os.path.basename(path) == "OctoPad-Setup-2.9.0.exe"
    with open(path, "rb") as handle:
        assert handle.read() == DATA
    assert seen[-1] == (len(DATA), len(DATA))
    assert mode(path) == 0o600


@pytest.mark.parametrize("data,sha", [
    (DATA, "0" * 64),            # wrong hash
    (DATA[:5], SHA),             # short body
    (DATA + b"extra", SHA),      # long body
])
def test_rejects_wrong_content_and_leaves_nothing(tmp_path, data, sha):
    with pytest.raises(download.DownloadError):
        download.download_verified("https://x/f.bin", sha, len(DATA),
                                   dest_dir=str(tmp_path), opener=_opener(data))
    assert list(tmp_path.iterdir()) == []


def test_cancel_removes_partial(tmp_path):
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(download.DownloadCancelled):
        download.download_verified("https://x/f.bin", SHA, len(DATA), dest_dir=str(tmp_path),
                                   cancel=cancel, opener=_opener(DATA))
    assert list(tmp_path.iterdir()) == []


def test_temp_dir_is_private():
    path = download.download_verified("https://x/f.bin", SHA, len(DATA), opener=_opener(DATA))
    assert mode(os.path.dirname(path)) == 0o700
    os.remove(path)
    os.rmdir(os.path.dirname(path))


def test_refuses_plain_http(tmp_path):
    with pytest.raises(download.DownloadError):
        download.download_verified("http://x/f.bin", SHA, len(DATA),
                                   dest_dir=str(tmp_path), opener=_opener(DATA))
