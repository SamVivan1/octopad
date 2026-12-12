import base64
import json

import pytest

from octopad_update import manifest


def _doc(**overrides):
    doc = {
        "schema": 1, "channel": "stable", "key_id": "app-2026",
        "version": "2.9.0", "released": "2026-12-20T10:00:00Z",
        "notes_url": "https://github.com/SamVivan1/octopad/releases/tag/v2.9.0",
        "app": {
            "linux": {"url": "https://github.com/x/octopad_2.9.0_all.deb",
                      "sha256": "a" * 64, "size": 100},
            "windows": {"url": "https://github.com/x/OctoPad-Setup-2.9.0.exe",
                        "sha256": "b" * 64, "size": 200},
        },
        "firmware": {
            "version": "2.9.0", "min_app": "2.9.0",
            "url": "https://github.com/x/octopad_2.9.0_firmware.bin",
            "sha256": "c" * 64, "size": 300,
            "key_id": "fw-2026", "signature": base64.b64encode(b"sig").decode(),
        },
    }
    doc.update(overrides)
    return json.dumps(doc).encode()


def test_accepts_signed_manifest(signing_key):
    sign, pub = signing_key
    data = _doc()
    m = manifest.parse(data, sign(data), {"app-2026": pub})
    assert m.version == "2.9.0"
    assert m.app["linux"].size == 100
    assert m.firmware.key_id == "fw-2026"
    assert m.firmware.signature == b"sig"


def test_rejects_tampered_manifest(signing_key):
    sign, pub = signing_key
    with pytest.raises(manifest.ManifestError):
        manifest.parse(_doc(version="9.9.9"), sign(_doc()), {"app-2026": pub})


def test_rejects_unknown_key_id(signing_key):
    sign, pub = signing_key
    data = _doc(key_id="app-2019")
    with pytest.raises(manifest.ManifestError):
        manifest.parse(data, sign(data), {"app-2026": pub})


GOOD = {"url": "https://x/y.deb", "sha256": "a" * 64, "size": 1}


@pytest.mark.parametrize("bad", [
    {"app": {"linux": dict(GOOD, url="http://x/y.deb")}},
    {"app": {"linux": dict(GOOD, sha256="A" * 64)}},
    {"app": {"linux": dict(GOOD, size=0)}},
    {"app": {"linux": dict(GOOD, size=True)}},
    {"app": {"linux": "nope"}},
    {"schema": 2},
    {"channel": "beta"},
    {"version": 2},
    {"notes_url": "file:///etc/passwd"},
    {"firmware": {"version": "2.9.0"}},
])
def test_rejects_bad_fields(signing_key, bad):
    sign, pub = signing_key
    data = _doc(**bad)
    with pytest.raises(manifest.ManifestError):
        manifest.parse(data, sign(data), {"app-2026": pub})


@pytest.mark.parametrize("body", [b"<html>portal</html>", b"[1]", b'{"schema": 1', b"\xff"])
def test_rejects_non_manifest_bodies(signing_key, body):
    sign, pub = signing_key
    with pytest.raises(manifest.ManifestError):
        manifest.parse(body, sign(body), {"app-2026": pub})
