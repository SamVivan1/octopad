"""Download a release asset and keep it only if size and SHA-256 match."""

import hashlib
import http.client
import os
import tempfile
import urllib.parse

from .feed import is_https, open_url

BLOCK = 65536


class DownloadError(Exception):
    pass


class DownloadCancelled(DownloadError):
    pass


def _stream(url, size, part, on_progress, cancel, opener) -> str:
    digest, done = hashlib.sha256(), 0
    with (opener or open_url)(url, 30.0) as response, open(part, "wb") as handle:
        if not is_https(url, response):
            raise DownloadError("the download redirected away from HTTPS")
        while True:
            if cancel is not None and cancel.is_set():
                raise DownloadCancelled("download cancelled")
            # One byte past the end so an oversized body is noticed.
            block = response.read(min(BLOCK, size - done + 1))
            if not block:
                break
            done += len(block)
            if done > size:
                raise DownloadError("the download is larger than expected")
            digest.update(block)
            handle.write(block)
            if on_progress is not None:
                on_progress(done, size)
    if done != size:
        raise DownloadError("the download ended early")
    return digest.hexdigest()


def download_verified(url, sha256, size, dest_dir=None, on_progress=None, cancel=None,
                      opener=None) -> str:
    if not url.startswith("https://"):
        raise DownloadError("downloads must use HTTPS")
    created = dest_dir is None
    if created:
        dest_dir = tempfile.mkdtemp(prefix="octopad-update-")  # mode 0700
    else:
        os.makedirs(dest_dir, mode=0o700, exist_ok=True)
    name = os.path.basename(urllib.parse.urlparse(url).path)
    path = os.path.join(dest_dir, name if name not in ("", ".", "..") else "update.bin")
    part = path + ".part"
    verified = False
    try:
        try:
            if _stream(url, size, part, on_progress, cancel, opener) != sha256:
                raise DownloadError("checksum mismatch, the download was discarded")
            os.chmod(part, 0o600)
            os.replace(part, path)
        except (OSError, http.client.HTTPException) as exc:
            raise DownloadError(f"download failed: {exc}") from None
        verified = True
        return path
    finally:
        if not verified:
            if os.path.exists(part):
                os.remove(part)
            if created:
                os.rmdir(dest_dir)
