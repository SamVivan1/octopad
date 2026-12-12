import base64
import json
import os
import stat
import subprocess
import sys

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "scripts", "gen_signing_keys.py")


def run(*args):
    return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)


def test_writes_private_key_and_prints_public_key(tmp_path):
    header = tmp_path / "pub.h"
    out = run("--out", str(tmp_path), "--c-header", str(header), "app-2026")
    assert out.returncode == 0, out.stderr
    pem = tmp_path / "app-2026.key.pem"
    assert stat.S_IMODE(pem.stat().st_mode) == 0o600
    public = base64.b64decode(json.loads(out.stdout)["app-2026"])
    assert len(public) > 60
    text = header.read_text()
    assert f"FIRMWARE_PUBLIC_KEY_DER_LEN = {len(public)};" in text
    assert "0x%02x" % public[-1] in text


def test_never_overwrites_an_existing_key(tmp_path):
    run("--out", str(tmp_path), "app-2026")
    before = (tmp_path / "app-2026.key.pem").read_bytes()
    assert run("--out", str(tmp_path), "app-2026").returncode != 0
    assert (tmp_path / "app-2026.key.pem").read_bytes() == before
