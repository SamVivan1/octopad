import os
import subprocess
import sys

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "scripts", "set_version.py")


def run(*args):
    return subprocess.run([sys.executable, SCRIPT, *args]).returncode


def test_script_writes_version_and_header(tmp_path):
    assert run("2.9.1", "--root", str(tmp_path)) == 0
    assert (tmp_path / "VERSION").read_text().strip() == "2.9.1"
    assert (tmp_path / "firmware_version.h").read_text().strip() == \
        '#define FIRMWARE_VERSION "2.9.1"'


def test_check_detects_drift(tmp_path):
    run("2.9.1", "--root", str(tmp_path))
    assert run("--check", "--root", str(tmp_path)) == 0
    (tmp_path / "VERSION").write_text("2.9.2\n")
    assert run("--check", "--root", str(tmp_path)) == 2


def test_rejects_a_non_version(tmp_path):
    assert run('2.9"; rm', "--root", str(tmp_path)) != 0
    assert not (tmp_path / "VERSION").exists()
