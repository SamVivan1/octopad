from types import SimpleNamespace

import pytest
import updater


def test_install_mode_detects_the_deb(monkeypatch):
    monkeypatch.setattr(updater.os.path, "realpath", lambda p: "/usr/lib/octopad/updater.py")
    assert updater.install_mode() == "deb"
    monkeypatch.setattr(updater.os.path, "realpath",
                        lambda p: "/home/u/octopad/linux-app/updater.py")
    assert updater.install_mode() == "source"


def _apt(monkeypatch, returncode, stderr=""):
    calls = []
    result = SimpleNamespace(returncode=returncode, stderr=stderr)
    monkeypatch.setattr(updater.subprocess, "run",
                        lambda argv, **kw: (calls.append(argv), result)[1])
    monkeypatch.setattr(updater, "relaunch", lambda: calls.append("relaunch"))
    return calls


def test_install_app_runs_pkexec_apt_get_then_relaunches(monkeypatch):
    calls = _apt(monkeypatch, 0)
    updater.install_app("/tmp/octopad_2.9.0_all.deb")
    assert calls == [["pkexec", "apt-get", "install", "-y", "/tmp/octopad_2.9.0_all.deb"],
                     "relaunch"]


@pytest.mark.parametrize("code,stderr,message", [
    (126, "", "cancelled"),
    (100, "E: unmet dependencies", "unmet dependencies"),
])
def test_failed_install_does_not_relaunch(monkeypatch, code, stderr, message):
    calls = _apt(monkeypatch, code, stderr)
    with pytest.raises(updater.UpdaterError, match=message):
        updater.install_app("/tmp/a.deb")
    assert "relaunch" not in calls


def test_relaunch_waits_for_this_instance_to_exit(monkeypatch):
    calls = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda argv, **kw: calls.append(argv))
    updater.relaunch()
    # The app is single-instance: starting before the old process is gone would
    # only activate the old one, which is about to quit.
    assert f"kill -0 {updater.os.getpid()}" in calls[0][2]
    assert calls[0][2].endswith("exec /usr/bin/octopad")
