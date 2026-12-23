// OTA = updating sensors over WiFi (M9). Signed images only: the updater refuses to boot an image whose RSA-2048
// signature doesn't match the public key built into this firmware. Rules (stages, timing): core/ota_policy.h.
// Implementations: ota.cpp (ESP8266), esp32c3/ota.cpp (custom sensor board).
#pragma once
#include <stdint.h>
#include <string>

// Installs signature checking. With no key in this build, OTA stays off (release builds until the founder creates
// the production key, M11).
void otaBegin(const std::string& deviceId);
// Call every loop. `canRun`: RUNNING, time valid, and no setup/upload in progress. May block for a minute while
// downloading, then restarts the sensor into the new version.
void otaPoll(uint32_t nowMs, bool canRun, const std::string& currentVersion);
#if defined(ESP32)
// Call after each accepted upload: a new version on trial is then kept instead of undone (core/ota_slots.h).
void otaUploadSucceeded();
#endif
