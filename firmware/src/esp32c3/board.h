// What the custom sensor board (ESP32-C3) does differently from the NodeMCU, apart from networking and updates:
// identity number, USB serial, watchdog, restart reasons, and the on-board SHT40.
// NOT TESTED ON HARDWARE: no board exists yet (hardware/sensor-pcb/README.md).
#pragma once
#include <stdint.h>

#include "sht40.h"

void boardBegin();  // first thing in setup()
uint32_t boardChipNumber();  // the number in "esp32-<number>"

struct BoardReset {
  uint32_t code;         // the ESP8266 codes used in uploads (core::esp32::resetCode)
  uint32_t cause, addr;  // after a crash: machine cause and crash address, else 0
  const char* name;
};
const BoardReset& boardReset();

void boardFeedWatchdog();  // inside long blocking work (downloading an update)

Sht40Driver& boardClimate();
