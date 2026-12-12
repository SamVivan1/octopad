// Signed firmware update over BLE. Protocol: octopad_update/ota.py.
#pragma once

#include <NimBLEDevice.h>

namespace ota {
// Adds the OTA service. Call before advertising starts; safe to call again
// after the BLE stack is re-initialised.
void setup(NimBLEServer* server);
// Idle/disconnect timeout and rollback confirmation.
void loop();
bool active();
}
