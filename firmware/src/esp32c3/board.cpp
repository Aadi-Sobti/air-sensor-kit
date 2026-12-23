#include "board.h"

#include <Arduino.h>
#include <Wire.h>
#include <esp_core_dump.h>
#include <esp_mac.h>
#include <esp_system.h>
#include <esp_task_wdt.h>

#include <memory>

#include "config.h"
#include "esp32_compat.h"

// TLS runs inside loop(); the default 8 KB stack leaves little room for certificate checks.
SET_LOOP_TASK_STACK_SIZE(16 * 1024);

// The host-tested mapping uses plain numbers; make sure they still mean the same in this core.
static_assert(ESP_RST_POWERON == 1 && ESP_RST_EXT == 2 && ESP_RST_SW == 3 && ESP_RST_PANIC == 4 &&
              ESP_RST_INT_WDT == 5 && ESP_RST_TASK_WDT == 6 && ESP_RST_WDT == 7 && ESP_RST_DEEPSLEEP == 8 &&
              ESP_RST_BROWNOUT == 9 && ESP_RST_USB == 11 && ESP_RST_JTAG == 12, "update core::esp32::resetCode");

// Longest normal blocking work is one upload (name lookup, connect, handshake, answer: up to 15 s each).
static const uint32_t kWatchdogMs = 120000;
static BoardReset gReset{};

static void readResetInfo() {
  int r = esp_reset_reason();
  gReset = {core::esp32::resetCode(r), 0, 0, core::esp32::resetName(r)};
  // The crash details were saved to the coredump partition. Take the two numbers, then erase the dump: it is a copy of
  // memory, which can include the WiFi password.
  if (esp_core_dump_image_check() != ESP_OK) return;
  if (gReset.code == 1 || gReset.code == 2 || gReset.code == 3) {
    std::unique_ptr<esp_core_dump_summary_t> s(new esp_core_dump_summary_t);
    if (esp_core_dump_get_summary(s.get()) == ESP_OK) {
      gReset.cause = s->ex_info.mcause;
      gReset.addr = s->exc_pc;
    }
  }
  esp_core_dump_image_erase();
}

void boardBegin() {
  // USB serial: with a computer attached but no program reading, a log line would otherwise block for up to 2 s.
  Serial.setTxTimeoutMs(10);
  readResetInfo();
  esp_task_wdt_config_t wdt = {.timeout_ms = kWatchdogMs, .idle_core_mask = 0, .trigger_panic = true};
  esp_task_wdt_reconfigure(&wdt);
  enableLoopWDT();  // the core feeds it before every loop()
}

void boardFeedWatchdog() { esp_task_wdt_reset(); }

const BoardReset& boardReset() { return gReset; }

uint32_t boardChipNumber() {
  uint8_t mac[6] = {};
  esp_efuse_mac_get_default(mac);
  return core::esp32::chipNumber(mac);
}

namespace {
class WireSht40Link : public Sht40Link {
 public:
  void begin() override {
    Wire.begin(PIN_SHT_SDA, PIN_SHT_SCL, 100000);
    Wire.setTimeOut(20);  // ms; a stuck bus must not hold up loop()
  }
  bool command(uint8_t cmd) override {
    Wire.beginTransmission(core::kSht40Address);
    Wire.write(cmd);
    return Wire.endTransmission() == 0;
  }
  bool read(uint8_t* buf, size_t n) override {
    if (Wire.requestFrom(core::kSht40Address, n) != n) return false;
    for (size_t i = 0; i < n; i++) buf[i] = static_cast<uint8_t>(Wire.read());
    return true;
  }
};
WireSht40Link gShtLink;
Sht40Driver gSht(gShtLink);
}  // namespace

Sht40Driver& boardClimate() { return gSht; }
