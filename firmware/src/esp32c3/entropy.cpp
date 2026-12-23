// Random bytes for the device secret and setup password (ESP32-C3).
// Espressif's documentation ("Random Number Generation"): esp_random() is only truly random while WiFi or Bluetooth is
// on (or a boot-time noise source is enabled); otherwise it is pseudo-random. So, like the ESP8266 version: turn the
// radio on, collect more than needed with timing jitter, condense with SHA-256, and turn the radio off again.
#include "entropy.h"

#include <Arduino.h>
#include <WiFi.h>
#include <esp_random.h>
#include <string.h>

#include "sha256.h"

void secureRandom(uint8_t* out, size_t n) {
  wifi_mode_t prev = WiFi.getMode();
  if (prev == WIFI_OFF) {
    WiFi.mode(WIFI_STA);
    delay(20);  // let the radio settle so the generator is fed by its noise
  }

  core::Sha256 pool;
  for (int i = 0; i < 64; i++) {
    uint8_t chunk[32];
    esp_fill_random(chunk, sizeof chunk);
    uint32_t cycles = ESP.getCycleCount();
    pool.update(chunk, sizeof chunk);
    pool.update(&cycles, sizeof cycles);
    delayMicroseconds(37 + (cycles & 31));
  }
  uint8_t seed[32];
  pool.finish(seed);

  size_t done = 0;
  for (uint32_t counter = 0; done < n; counter++) {
    core::Sha256 h;
    uint32_t extra = esp_random();
    h.update(seed, sizeof seed);
    h.update(&counter, sizeof counter);
    h.update(&extra, sizeof extra);
    uint8_t block[32];
    h.finish(block);
    size_t take = n - done < sizeof block ? n - done : sizeof block;
    memcpy(out + done, block, take);
    memset(block, 0, sizeof block);
    done += take;
  }
  memset(seed, 0, sizeof seed);

  if (prev == WIFI_OFF) WiFi.mode(WIFI_OFF);
}
