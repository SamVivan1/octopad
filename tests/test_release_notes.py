import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "release_notes.py")


def _run(*args):
    return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True,
                          text=True, encoding="utf-8", check=False)


def _changelog(tmp_path):
    path = tmp_path / "CHANGELOG.md"
    path.write_text("# Changelog\n\n## [1.1.0] - 2026-01-02\n\n### Added\n- New.\n\n"
                    "## [1.0.0] - 2026-01-01\n\n## [0.9.0]\n- Old.\n", encoding="utf-8")
    return str(path)


def test_prints_only_the_requested_section(tmp_path):
    result = _run("1.1.0", "--changelog", _changelog(tmp_path))
    assert result.returncode == 0
    assert result.stdout == "### Added\n- New.\n"


def test_fails_when_the_section_is_missing_or_empty(tmp_path):
    for version in ("2.0.0", "1.0.0"):
        assert _run(version, "--changelog", _changelog(tmp_path)).returncode != 0


def test_the_current_version_has_release_notes():
    with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as handle:
        assert _run(handle.read().strip()).returncode == 0


def test_ci_publishes_the_changelog_section():
    with open(os.path.join(ROOT, ".github", "workflows", "build.yml"), encoding="utf-8") as handle:
        workflow = handle.read()
    assert "scripts/release_notes.py" in workflow and "--notes-file" in workflow
