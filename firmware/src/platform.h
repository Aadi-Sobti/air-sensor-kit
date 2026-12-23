// The few places where WiFi code needs different calls on the two chips: NodeMCU (ESP8266, v1 kits) and the custom
// sensor board (ESP32-C3). Bigger differences have their own files: src/*.cpp for the ESP8266 and src/esp32c3/ for the
// ESP32-C3 (see build_src_filter in platformio.ini). The setup page's web server: platform_web.h.
#pragma once
#include <Arduino.h>

#if defined(ESP32)
#include <WiFi.h>

#include "esp32_compat.h"

#define PLATFORM_WIFI_OPEN WIFI_AUTH_OPEN
inline void platformWifiWake() {}  // the ESP32's radio starts with WiFi.mode()
inline uint32_t platformMaxFreeBlock() { return ESP.getMaxAllocHeap(); }
#else
#include <ESP8266WiFi.h>

#define PLATFORM_WIFI_OPEN ENC_TYPE_NONE
inline void platformWifiWake() { WiFi.forceSleepWake(); }
inline uint32_t platformMaxFreeBlock() { return ESP.getMaxFreeBlockSize(); }
#endif
