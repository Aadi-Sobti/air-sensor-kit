// The ONE place for pins, names, and versions. ESP8266: never use D3/D4/D8 for sensors.
#pragma once

#define PROJECT_NAME "ProseFire"   // placeholder name (decisions.md #1)
#define AP_PREFIX PROJECT_NAME     // soft AP: <AP_PREFIX>-Setup-<SHORTCODE>, must stay <= 32 chars
#define FW_VERSION "0.8.0"

#ifndef FW_ENV
#define FW_ENV "unknown"
#endif

// Upload endpoint: a Firebase Hosting rewrite to the ingest function, so the backend can move without a firmware
// change. Dev project for now; the production domain replaces this before launch (M11).
#define INGEST_HOST "prosefire-dev.web.app"
#define INGEST_PATH "/api/v1/ingest"
#define SITE_URL "https://prosefire-dev.web.app"

// Serial (USB): logs + Improv setup + factory mode
#define SERIAL_BAUD 115200

// Dust sensor model (decision 2026-12-01). v1 kits ship the Plantower PMS5003T, which also reports temperature and
// humidity in the same frame, on the same adapter board and wires. The frame has no model field and the two models
// can't be told apart reliably from the data (see lib/core/src/pms5003.h), so the model is a build setting:
//   1 = PMS5003T (default: release, dev, dev-fake)   0 = plain PMS5003 (env dev-pms5003, e.g. the bench board, and
//   the custom sensor board's envs, where an on-board SHT40 measures temperature/humidity)
// A plain PMS5003 built as T would send its >5.0/>10 um counts as temperature/humidity, so match the build to the part.
#ifndef PMS_MODEL_T
#define PMS_MODEL_T 1
#endif

#if defined(ESP32)
// ---- Custom sensor board r1 (ESP32-C3). Pinout: hardware/sensor-pcb/README.md. NOT TESTED ON HARDWARE yet. ----
#define CHIP_NAME "ESP32-C3"

#define PMS_BAUD 9600
#define PIN_PMS_RX 10     // PMS TXD -> ESP (hardware serial port 1)
#define PIN_PMS_TX 3      // ESP -> PMS RXD
#define PIN_PMS_SET 1     // high = running, low = sleep
#define PIN_PMS_RESET 0   // low = reset

#define PIN_SHT_SDA 4     // on-board SHT40, I2C address 0x44
#define PIN_SHT_SCL 5

// Status LED: blue, ACTIVE-LOW
#define PIN_LED 6
#define LED_ON LOW
#define LED_OFF HIGH

// SETUP button: long-press 5 s = setup reset. Boot pin: held while plugging in, it starts USB recovery mode.
#define PIN_FLASH_BUTTON 9

// Also boot pins (the board pulls them up; don't use them): GPIO2, GPIO8. USB is GPIO18/19.

#else
// ---- NodeMCU V3 (ESP8266): v1 kits ----
#define CHIP_NAME "ESP8266"

// PMS5003(T) on EspSoftwareSerial at 9600 8N1 (datasheet)
#define PMS_BAUD 9600
#define PIN_PMS_RX 5   // D1: PMS TXD -> ESP
#define PIN_PMS_TX 4   // D2: ESP -> PMS RXD

// Status LED: onboard, ACTIVE-LOW
#define PIN_LED 2      // D4
#define LED_ON LOW
#define LED_OFF HIGH

// FLASH button: long-press 5 s = setup reset (input after boot only)
#define PIN_FLASH_BUTTON 0  // D3

// Reserved (unused since the PMS5003T measures temperature/humidity; kept free for a later add-on sensor)
#define PIN_RESERVED_DHT22 13   // D7
#define PIN_RESERVED_I2C_SDA 14 // D5 (call Wire.begin(sda, scl) explicitly; D1/D2 are taken)
#define PIN_RESERVED_I2C_SCL 12 // D6

// Never use D3/D4/D8 for sensors: boot-strapping pins.
#endif
