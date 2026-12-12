import pytest

from octopad_update import semver


def test_orders_numeric_parts():
    assert semver.is_newer("2.10.0", "2.9.9")
    assert not semver.is_newer("2.9.0", "2.9.0")
    assert not semver.is_newer("2.8.9", "2.9.0")


def test_prerelease_sorts_below_its_release():
    assert semver.is_newer("2.9.0", "2.9.0-0.dev.20261212.gabc1234")
    assert not semver.is_newer("2.9.0-0.dev.20261212.gabc1234", "2.9.0")
    assert semver.is_newer("2.9.0-rc.10", "2.9.0-rc.9")


def test_dev_build_is_detected():
    assert semver.is_dev("2.8.0-0.dev.20261212.gabc1234")
    assert semver.is_dev("2.8.0+dev")
    assert not semver.is_dev("2.9.0")


@pytest.mark.parametrize("bad", ["2.9", "v2.9.0", "2.9.0 ", "2.9.0\n", ""])
def test_invalid_version_rejected(bad):
    with pytest.raises(ValueError):
        semver.parse(bad)
