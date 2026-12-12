#include "ota.h"

#include <Arduino.h>
#include <Preferences.h>
#include <esp_ota_ops.h>
#include <mbedtls/base64.h>
#include <mbedtls/pk.h>
#include <mbedtls/sha256.h>

#include <algorithm>

#include "firmware_public_key.h"
#include "firmware_version.h"
#include "ota_version.h"

// Keep a freshly updated image "pending" until ota::loop() has seen the pad up,
// so the bootloader reverts an image that crashes first.
extern "C" bool verifyRollbackLater() { return true; }

namespace {

const char* const SERVICE_UUID_OTA = "6f63746f-7061-4430-8001-000000000006";
const char* const CTRL_UUID = "6f63746f-7061-4430-8001-000000000004";
const char* const DATA_UUID = "6f63746f-7061-4430-8001-000000000005";

constexpr size_t SECTOR = 4096;
constexpr unsigned long IDLE_TIMEOUT_MS = 30000;

struct Message {
  uint8_t* buffer;  // nullptr marks the end of the image
  size_t length;
};

Preferences prefs;
NimBLEServer* server = nullptr;
NimBLECharacteristic* ctrl = nullptr;
QueueHandle_t freeBuffers = nullptr;
QueueHandle_t pending = nullptr;

// Set by BEGIN (BLE host task) while the writer is idle; cleared by the writer
// once everything is torn down. The writer owns the flash handle in between.
volatile bool activeFlag = false;
const char* volatile abortCode = nullptr;
volatile unsigned long lastActivity = 0;
uint16_t owner = 0;
char lastResult[32] = "ERR:BADREQ";  // why the last session ended

esp_ota_handle_t handle = 0;
const esp_partition_t* target = nullptr;
mbedtls_sha256_context hashContext;
uint8_t signature[80];
size_t signatureLength = 0;
size_t total = 0;
size_t received = 0;   // bytes written to flash
size_t accepted = 0;   // bytes taken from the link
uint8_t* filling = nullptr;
size_t filled = 0;

void status(const char* format, ...) {
  char text[32];
  va_list args;
  va_start(args, format);
  vsnprintf(text, sizeof(text), format, args);
  va_end(args);
  if (ctrl != nullptr) {
    ctrl->setValue((const uint8_t*)text, strlen(text));
  }
}

void requestAbort(const char* code) {
  if (activeFlag && abortCode == nullptr) {
    abortCode = code;
  }
}

// Writer task only: drop the queued sectors and release the session.
void finish(const char* result, bool abortHandle) {
  if (abortHandle) {
    esp_ota_abort(handle);
  }
  mbedtls_sha256_free(&hashContext);
  Message message;
  while (xQueueReceive(pending, &message, 0) == pdTRUE) {
    if (message.buffer != nullptr) {
      xQueueSend(freeBuffers, &message.buffer, 0);
    }
  }
  snprintf(lastResult, sizeof(lastResult), "%s", result);
  status("%s", result);
  abortCode = nullptr;
  activeFlag = false;
}

// Writer task only: verify the signature over what was written, then commit.
void commit() {
  uint8_t digest[32];
  mbedtls_sha256_finish(&hashContext, digest);
  if (received != total) {
    finish("ERR:SIZE", true);
    return;
  }
  if (esp_ota_end(handle) != ESP_OK) {  // releases the handle either way
    finish("ERR:IMAGE", false);
    return;
  }
  mbedtls_pk_context key;
  mbedtls_pk_init(&key);
  bool valid =
      mbedtls_pk_parse_public_key(&key, FIRMWARE_PUBLIC_KEY_DER, FIRMWARE_PUBLIC_KEY_DER_LEN) == 0 &&
      mbedtls_pk_verify(&key, MBEDTLS_MD_SHA256, digest, sizeof(digest), signature,
                        signatureLength) == 0;
  mbedtls_pk_free(&key);
  if (!valid) {
    finish("ERR:SIG", false);
    return;
  }
  if (esp_ota_set_boot_partition(target) != ESP_OK) {
    finish("ERR:FLASH", false);
    return;
  }
  status("OK");
  vTaskDelay(pdMS_TO_TICKS(500));  // let the app read the result
  ESP.restart();
}

void writerTask(void*) {
  for (;;) {
    Message message;
    bool got = xQueueReceive(pending, &message, pdMS_TO_TICKS(100)) == pdTRUE;
    if (got && message.buffer != nullptr) {
      if (activeFlag && abortCode == nullptr) {
        mbedtls_sha256_update(&hashContext, message.buffer, message.length);
        if (esp_ota_write(handle, message.buffer, message.length) == ESP_OK) {
          received += message.length;
          lastActivity = millis();
          status("RECV:%u", (unsigned)received);
        } else {
          requestAbort("ERR:FLASH");
        }
      }
      xQueueSend(freeBuffers, &message.buffer, 0);
    }
    if (activeFlag && abortCode != nullptr) {
      finish(abortCode, true);
    } else if (activeFlag && got && message.buffer == nullptr) {
      commit();
    }
  }
}

void begin(const String& command, uint16_t connection) {
  if (activeFlag) {
    status("ERR:BUSY");
    return;
  }
  unsigned long size = 0;
  char digest[65] = {0}, version[40] = {0}, keyId[16] = {0}, encoded[112] = {0}, extra = 0;
  if (sscanf(command.c_str(), "BEGIN %lu %64s %39s %15s %111s %c", &size, digest, version,
             keyId, encoded, &extra) != 5 ||
      strlen(digest) != 64 || strspn(digest, "0123456789abcdef") != 64 ||
      mbedtls_base64_decode(signature, sizeof(signature), &signatureLength,
                            (const uint8_t*)encoded, strlen(encoded)) != 0 ||
      signatureLength < 8) {
    status("ERR:BADREQ");
    return;
  }
  String highest = prefs.getString("min_version", "0.0.0");
  if (!validVersion(version) || compareVersion(version, FIRMWARE_VERSION) <= 0 ||
      compareVersion(version, highest.c_str()) <= 0) {
    status("ERR:VERSION");
    return;
  }
  target = esp_ota_get_next_update_partition(nullptr);
  if (target == nullptr || size == 0 || size > target->size) {
    status("ERR:SIZE");
    return;
  }
  // Sequential writes erase sector by sector in the writer task, instead of
  // stalling the BLE host task here for seconds.
  if (esp_ota_begin(target, OTA_WITH_SEQUENTIAL_WRITES, &handle) != ESP_OK) {
    status("ERR:FLASH");
    return;
  }
  // The signature covers "<version>\n<image>", so an old image cannot be
  // replayed under a newer version number.
  mbedtls_sha256_init(&hashContext);
  mbedtls_sha256_starts(&hashContext, 0);
  mbedtls_sha256_update(&hashContext, (const uint8_t*)version, strlen(version));
  mbedtls_sha256_update(&hashContext, (const uint8_t*)"\n", 1);
  total = size;
  received = accepted = 0;
  if (filling != nullptr) {
    xQueueSend(freeBuffers, &filling, 0);
    filling = nullptr;
  }
  filled = 0;
  owner = connection;
  abortCode = nullptr;
  lastActivity = millis();
  status("READY");
  activeFlag = true;
}

void flush() {
  Message message = {filling, filled};
  xQueueSend(pending, &message, portMAX_DELAY);  // room for every buffer
  filling = nullptr;
  filled = 0;
}

void end() {
  if (!activeFlag) {
    // The write itself replaced the value, so put the reason back.
    status("%s", lastResult);
    return;
  }
  if (filling != nullptr && filled > 0) {
    flush();
  }
  Message done = {nullptr, 0};
  xQueueSend(pending, &done, portMAX_DELAY);
}

class ControlCallbacks : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* characteristic, NimBLEConnInfo& info) override {
    // Read before answering: the reply replaces the characteristic's value.
    String command = characteristic->getValue().c_str();
    if (!info.isBonded() || !info.isEncrypted()) {
      status("ERR:AUTH");
      return;
    }
    if (activeFlag && info.getConnHandle() != owner) {
      return;  // another host must not disturb the transfer
    }
    if (command == "MTU") {
      status("MTU:%u", (unsigned)info.getMTU());
    } else if (command == "ABORT") {
      if (activeFlag) {
        requestAbort("ABORTED");
      } else {
        status("ABORTED");
      }
    } else if (command.startsWith("BEGIN ")) {
      begin(command, info.getConnHandle());
    } else if (command == "END") {
      end();
    } else {
      status("ERR:BADREQ");
    }
  }
};

class DataCallbacks : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* characteristic, NimBLEConnInfo& info) override {
    if (!activeFlag || abortCode != nullptr || info.getConnHandle() != owner ||
        !info.isBonded() || !info.isEncrypted()) {
      return;
    }
    NimBLEAttValue value = characteristic->getValue();
    const uint8_t* bytes = value.data();
    size_t length = value.length();
    if (length > total - accepted) {
      requestAbort("ERR:SIZE");
      return;
    }
    lastActivity = millis();
    while (length > 0) {
      // Waiting here delays the write response, which paces the sender.
      if (filling == nullptr && xQueueReceive(freeBuffers, &filling, pdMS_TO_TICKS(2000)) != pdTRUE) {
        requestAbort("ERR:BUSY");
        return;
      }
      size_t part = std::min(length, SECTOR - filled);
      memcpy(filling + filled, bytes, part);
      filled += part;
      accepted += part;
      bytes += part;
      length -= part;
      if (filled == SECTOR) {
        flush();
      }
    }
  }
};

ControlCallbacks controlCallbacks;
DataCallbacks dataCallbacks;

bool ownerConnected() {
  for (uint16_t peer : server->getPeerDevices()) {
    if (peer == owner) {
      return true;
    }
  }
  return false;
}

}  // namespace

namespace ota {

void setup(NimBLEServer* bleServer) {
  server = bleServer;
  if (pending == nullptr) {
    static uint8_t buffers[2][SECTOR];
    prefs.begin("otameta", false);
    freeBuffers = xQueueCreate(2, sizeof(uint8_t*));
    pending = xQueueCreate(3, sizeof(Message));
    for (auto& buffer : buffers) {
      uint8_t* pointer = buffer;
      xQueueSend(freeBuffers, &pointer, 0);
    }
    xTaskCreate(writerTask, "ota", 8192, nullptr, 1, nullptr);
  }
  NimBLEService* service = server->createService(SERVICE_UUID_OTA);
  ctrl = service->createCharacteristic(
      CTRL_UUID, NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_ENC | NIMBLE_PROPERTY::READ |
                     NIMBLE_PROPERTY::READ_ENC);
  ctrl->setCallbacks(&controlCallbacks);
  NimBLECharacteristic* data = service->createCharacteristic(
      DATA_UUID, NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_ENC);
  data->setCallbacks(&dataCallbacks);
  service->start();
}

void loop() {
  if (activeFlag) {
    // Read the timestamp before the clock: another task updates it, and a
    // newer value than millis() would wrap the subtraction into a timeout.
    unsigned long seen = lastActivity;
    if (!ownerConnected()) {
      requestAbort("ERR:LINK");
    } else if (millis() - seen > IDLE_TIMEOUT_MS) {
      requestAbort("ERR:TIMEOUT");
    }
    return;
  }
  static bool confirmed = false;
  if (confirmed || millis() < 3000) {
    return;
  }
  confirmed = true;
  esp_ota_img_states_t state;
  if (esp_ota_get_state_partition(esp_ota_get_running_partition(), &state) == ESP_OK &&
      state == ESP_OTA_IMG_PENDING_VERIFY) {
    esp_ota_mark_app_valid_cancel_rollback();
    prefs.putString("min_version", FIRMWARE_VERSION);
  }
}

bool active() { return activeFlag; }

}  // namespace ota
