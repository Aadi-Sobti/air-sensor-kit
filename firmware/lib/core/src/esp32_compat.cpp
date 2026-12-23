#include "esp32_compat.h"

namespace core {
namespace esp32 {

uint32_t chipNumber(const uint8_t mac[6]) {
  return static_cast<uint32_t>(mac[2]) << 24 | static_cast<uint32_t>(mac[3]) << 16 |
         static_cast<uint32_t>(mac[4]) << 8 | mac[5];
}

// esp_reset_reason_t: 0 unknown, 1 power on, 2 external pin, 3 software, 4 panic, 5 interrupt watchdog,
// 6 task watchdog, 7 other watchdog, 8 deep sleep, 9 brownout, 10 SDIO, 11 USB, 12 JTAG.
uint32_t resetCode(int r) {
  switch (r) {
    case 1: return 0;
    case 5: case 7: return 1;
    case 4: return 2;
    case 6: return 3;
    case 3: return 4;
    case 8: return 5;
    case 2: case 11: case 12: return 6;
    case 9: return 7;
  }
  return 99;
}

const char* resetName(int r) {
  switch (resetCode(r)) {
    case 0: return "PowerOn";
    case 1: return "HardwareWatchdog";
    case 2: return "Crash";
    case 3: return "SoftwareWatchdog";
    case 4: return "Restart";
    case 5: return "DeepSleep";
    case 6: return "External";
    case 7: return "Brownout";
  }
  return "Unknown";
}

bool wifiAuthFailure(int reason) {
  // 14 MIC failure, 15 4-way handshake timeout, 202 authentication failed, 204 handshake timeout
  return reason == 14 || reason == 15 || reason == 202 || reason == 204;
}

static int cmp(const CertTime& a, const CertTime& b) {
  const int x[] = {a.year, a.mon, a.day, a.hour, a.min, a.sec}, y[] = {b.year, b.mon, b.day, b.hour, b.min, b.sec};
  for (int i = 0; i < 6; i++)
    if (x[i] != y[i]) return x[i] < y[i] ? -1 : 1;
  return 0;
}

bool certDatesValid(const CertTime& from, const CertTime& to, const CertTime& now) {
  return cmp(from, now) <= 0 && cmp(now, to) <= 0;
}

}  // namespace esp32
}  // namespace core
