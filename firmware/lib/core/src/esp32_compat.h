// Small decisions the ESP32-C3 build (custom sensor board) needs because its Arduino core differs from the ESP8266's.
// Pure C++ (native-testable). The numbers are the ESP-IDF 5.5 / Arduino core 3.3.12 values; src/esp32c3/ checks them
// against the real headers at compile time.
#pragma once
#include <cstddef>
#include <cstdint>
#include <string>

namespace core {
namespace esp32 {

// The number in the sensor's ID ("esp32-<number>"): the last 4 bytes of the chip's WiFi (MAC) address, as one number.
// Same idea as the ESP8266's chip ID (its last 3 bytes). Founder decision 2026-12-23.
uint32_t chipNumber(const uint8_t mac[6]);

// esp_reset_reason_t -> the ESP8266 codes that uploads already use (upload_payload.h), so the whole fleet reads the
// same way: 0 power on, 1 hardware watchdog, 2 crash, 3 software watchdog, 4 restart, 5 deep sleep, 6 reset pin/USB.
// New here: 7 = brownout (the supply voltage dipped). Unknown reasons = 99.
uint32_t resetCode(int espResetReason);
const char* resetName(int espResetReason);  // for the boot log line

// WiFi disconnect reasons (wifi_err_reason_t) that mean "the password was refused". The ESP32 has no
// WL_WRONG_PASSWORD status. One such failure can be a weak signal, so a credential test needs kAuthFailuresNeeded.
bool wifiAuthFailure(int reason);
constexpr int kAuthFailuresNeeded = 2;

// This core's TLS library is built without certificate date checks (MBEDTLS_HAVE_TIME_DATE is off), so the firmware
// checks them itself. All values are UTC.
struct CertTime {
  int year, mon, day, hour, min, sec;
};
bool certDatesValid(const CertTime& from, const CertTime& to, const CertTime& now);

}  // namespace esp32
}  // namespace core
