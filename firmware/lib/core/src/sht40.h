// Sensirion SHT40 temperature/humidity sensor (custom sensor board, I2C address 0x44): protocol, driver, averaging.
// Pure C++ (native-testable); the I2C bus sits behind Sht40Link. No other board uses this.
//
// Source: Sensirion "Datasheet SHT4x", sections "I2C communication", "Data type & length", "Checksum calculation",
// "Command overview" and "Conversion of signal output" (https://sensirion.com/products/catalog/SHT40):
//  - Command 0xFD = measure T and RH with high precision; the result is ready after at most 8.3 ms.
//  - Command 0x94 = soft reset (at most 1 ms).
//  - Answer: 6 bytes = T (16-bit big-endian), CRC, RH (16-bit big-endian), CRC. CRC-8 polynomial 0x31, start value
//    0xFF, no final XOR; check value CRC(0xBEEF) = 0x92.
//  - T[C] = -45 + 175 * raw / 65535. RH[%] = -6 + 125 * raw / 65535, cropped to 0..100.
// NOT TESTED ON HARDWARE yet: no sensor board exists (hardware/sensor-pcb/README.md).
#pragma once
#include <cstddef>
#include <cstdint>

#include "pms5003.h"

namespace core {

constexpr uint8_t kSht40Address = 0x44;
constexpr uint8_t kSht40MeasureHigh = 0xFD;
constexpr uint8_t kSht40SoftReset = 0x94;
constexpr size_t kSht40ReplySize = 6;

uint8_t sht40Crc(const uint8_t* data, size_t n);
float sht40TempC(uint16_t raw);
float sht40Rh(uint16_t raw);  // cropped to 0..100
// Checks both checksums, converts, and rejects temperatures the server wouldn't accept (outside -40..85 C).
bool sht40Decode(const uint8_t reply[kSht40ReplySize], float& tempC, float& rh);

}  // namespace core

class Sht40Link {
 public:
  virtual ~Sht40Link() {}
  virtual void begin() = 0;
  virtual bool command(uint8_t cmd) = 0;            // false: nobody answered at 0x44
  virtual bool read(uint8_t* buf, size_t n) = 0;    // false: fewer than n bytes
};

// Non-blocking: poll() starts a measurement, and a later poll() collects it.
class Sht40Driver {
 public:
  explicit Sht40Driver(Sht40Link& link) : link_(link) {}
  void begin(uint32_t nowMs);
  void poll(uint32_t nowMs);
  // Puts the interval's mean temperature/humidity into a PM average and starts a new interval. With no good sample,
  // climate_samples stays 0, which is uploaded as null.
  void takeInto(core::PmsAverage& out);
  bool healthy(uint32_t nowMs) const { return has_ && nowMs - lastGood_ < kSilenceMs; }
  uint32_t errors() const { return errors_; }  // no answer, bad checksum, or implausible value

  static constexpr uint32_t kPeriodMs = 5000;
  static constexpr uint32_t kMeasureMs = 10;    // datasheet maximum 8.3 ms
  static constexpr uint32_t kSilenceMs = 30000;

 private:
  void fail();
  Sht40Link& link_;
  bool measuring_ = false, has_ = false;
  uint32_t started_ = 0, lastGood_ = 0;
  uint32_t errors_ = 0;
  uint8_t failsInARow_ = 0;
  uint16_t n_ = 0;
  float sumT_ = 0, sumRh_ = 0;
};
