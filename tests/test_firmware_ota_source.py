import os
import re
import shutil
import subprocess

import pytest

from octopad_update import ota

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
        return handle.read()


def test_ota_module_uses_the_app_protocol():
    src = _read("ota.cpp")
    assert ota.OTA_CTRL_UUID in src
    assert ota.OTA_DATA_UUID in src
    assert "RECV:%" in src and "ERR:" in src and "MTU:" in src


def test_rollback_override_uses_c_linkage():
    src = _read("ota.cpp")
    assert re.search(r'extern\s+"C"\s+bool\s+verifyRollbackLater\s*\(\s*\)', src)
    assert "esp_ota_mark_app_valid_cancel_rollback" in src


def test_firmware_calls_the_ota_hooks():
    src = _read("octopad.ino")
    assert '#include "ota.h"' in src
    assert "ota::setup(" in src
    assert "ota::loop()" in src


VERSION_PROBE = """
#include <cstdio>
#include <cassert>
#include "ota_version.h"
int main() {
  assert(compareVersion("2.10.0", "2.9.9") > 0);
  assert(compareVersion("2.9.0", "2.9.0") == 0);
  assert(compareVersion("2.8.9", "2.9.0") < 0);
  assert(compareVersion("2.9.0", "2.9.0-0.dev.20261212.gabc1234") > 0);
  assert(compareVersion("2.9.0-0.dev.20261213.g0", "2.9.0-0.dev.20261212.gf") > 0);
  assert(validVersion("2.9.0"));
  assert(validVersion("2.8.0-0.dev.20261212.gabc1234"));
  assert(!validVersion("2.9"));
  assert(!validVersion("2.9.0 x"));
  assert(!validVersion("2.9.0junk"));
  assert(!validVersion(""));
  return 0;
}
"""


@pytest.mark.skipif(shutil.which("g++") is None, reason="needs a host compiler")
def test_firmware_version_ordering(tmp_path):
    (tmp_path / "probe.cpp").write_text(VERSION_PROBE)
    subprocess.run(["g++", "-I", ROOT, str(tmp_path / "probe.cpp"), "-o",
                    str(tmp_path / "probe")], check=True)
    subprocess.run([str(tmp_path / "probe")], check=True)


def test_stored_host_address_is_not_byte_reversed():
    # rememberBond() stores getVal(), which is NimBLE's native order; the
    # NimBLEAddress(bytes, type) constructor reverses its input, so the
    # whitelist would reject the bonded host on every reconnect.
    src = _read("octopad.ino")
    body = src[src.index("NimBLEAddress hostAddress(uint8_t slot) {"):]
    body = body[:body.index("\n}")]
    assert "ble_addr_t" in body and "NimBLEAddress(hostAddr[slot]" not in body


def test_pad_advertises_its_name():
    assert "adv->setName(deviceName.c_str())" in _read("octopad.ino")
