#include "dev_log.h"
#include "../log.h"

#include <Arduino.h>

void devLogBootDetails() {
#if defined(ESP32)
  LOGF("[dev] core=%s sdk=%s flash=%lu cpu_mhz=%lu sketch=%lu slot=%lu\n", ESP.getCoreVersion(), ESP.getSdkVersion(),
       (unsigned long)ESP.getFlashChipSize(), (unsigned long)ESP.getCpuFreqMHz(), (unsigned long)ESP.getSketchSize(),
       (unsigned long)ESP.getFreeSketchSpace());
#else
  LOGF("[dev] core=%s sdk=%s flash=%u cpu_mhz=%u sketch=%u free_sketch=%u\n",
                ESP.getCoreVersion().c_str(), ESP.getSdkVersion(), ESP.getFlashChipRealSize(),
                ESP.getCpuFreqMHz(), ESP.getSketchSize(), ESP.getFreeSketchSpace());
#endif
}

void devLogPortalRequest(SetupWebServer& server) {
  static uint8_t logged = 0;
  if (logged >= 60) return;
  logged++;
  String host = server.hostHeader();
  if (host.length() > 48) host = host.substring(0, 48);
  String path = server.uri();
  if (path.length() > 48) path = path.substring(0, 48);
  LOGF("[portal] req %s %s%s\n", server.method() == HTTP_POST ? "POST" : "GET", host.c_str(), path.c_str());
}
