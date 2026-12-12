import os
import subprocess
import sys

import pytest
from cryptography.hazmat.primitives import serialization

from octopad_update import manifest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "release_manifest.py")


def run(*args):
    return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)


@pytest.fixture
def release(tmp_path):
    keys = tmp_path / "keys"
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "gen_signing_keys.py"),
                    "--out", str(keys), "app-2026", "fw-2026"], check=True,
                   capture_output=True)
    for name in ("linux.deb", "windows.exe"):
        (tmp_path / name).write_bytes(b"payload-" + name.encode())
    (tmp_path / "firmware.bin").write_bytes(b"\xe9image\x002.9.0\x00")
    args = ["--version", "2.9.0", "--tag", "v2.9.0",
            "--base-url", "https://github.com/x/y/releases/download/v2.9.0",
            "--linux", str(tmp_path / "linux.deb"),
            "--windows", str(tmp_path / "windows.exe"),
            "--firmware", str(tmp_path / "firmware.bin"),
            "--app-key", str(keys / "app-2026.key.pem"),
            "--firmware-key", str(keys / "fw-2026.key.pem"),
            "--out", str(tmp_path / "out")]
    return tmp_path, args


def test_builds_a_verifiable_manifest(release):
    tmp_path, args = release
    result = run(*args)
    assert result.returncode == 0, result.stderr
    pem = (tmp_path / "keys" / "app-2026.key.pem").read_bytes()
    public = serialization.load_pem_private_key(pem, None).public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    m = manifest.parse((tmp_path / "out" / "latest.json").read_bytes(),
                       (tmp_path / "out" / "latest.json.sig").read_bytes(),
                       {"app-2026": public})
    assert m.version == m.firmware.version == "2.9.0"
    assert m.app["linux"].size == len(b"payload-linux.deb")
    assert m.app["windows"].url.endswith("/v2.9.0/windows.exe")


def test_rejects_firmware_built_for_another_version(release):
    tmp_path, args = release
    (tmp_path / "firmware.bin").write_bytes(b"\xe9image\x002.8.0\x00")
    assert run(*args).returncode != 0
    assert not (tmp_path / "out" / "latest.json").exists()


def test_verify_refuses_a_manifest_signed_with_other_keys(release):
    tmp_path, args = release
    assert run(*args).returncode == 0
    assert run("--verify", str(tmp_path / "out")).returncode == 1
