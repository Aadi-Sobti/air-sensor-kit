#include "sht40.h"

namespace core {

uint8_t sht40Crc(const uint8_t* data, size_t n) {
  uint8_t crc = 0xFF;
  for (size_t i = 0; i < n; i++) {
    crc ^= data[i];
    for (int b = 0; b < 8; b++) crc = (crc & 0x80) ? static_cast<uint8_t>((crc << 1) ^ 0x31) : static_cast<uint8_t>(crc << 1);
  }
  return crc;
}

float sht40TempC(uint16_t raw) { return -45.0f + 175.0f * raw / 65535.0f; }

float sht40Rh(uint16_t raw) {
  float rh = -6.0f + 125.0f * raw / 65535.0f;
  return rh < 0 ? 0 : rh > 100 ? 100 : rh;
}

bool sht40Decode(const uint8_t r[kSht40ReplySize], float& tempC, float& rh) {
  if (sht40Crc(r, 2) != r[2] || sht40Crc(r + 3, 2) != r[5]) return false;
  float t = sht40TempC(static_cast<uint16_t>(r[0] << 8 | r[1]));
  if (t < kPmsTempMin10 / 10.0f || t > kPmsTempMax10 / 10.0f) return false;
  tempC = t;
  rh = sht40Rh(static_cast<uint16_t>(r[3] << 8 | r[4]));
  return true;
}

}  // namespace core

void Sht40Driver::begin(uint32_t nowMs) {
  link_.begin();
  link_.command(core::kSht40SoftReset);  // a sensor stuck by a restart mid-measurement starts clean
  started_ = nowMs;                      // first measurement one period from now
}

void Sht40Driver::fail() {
  errors_++;
  if (++failsInARow_ >= 3) {
    failsInARow_ = 0;
    link_.command(core::kSht40SoftReset);
  }
}

void Sht40Driver::poll(uint32_t nowMs) {
  if (measuring_) {
    if (nowMs - started_ < kMeasureMs) return;
    measuring_ = false;
    uint8_t r[core::kSht40ReplySize];
    float t, rh;
    if (!link_.read(r, sizeof r) || !core::sht40Decode(r, t, rh)) {
      fail();
      return;
    }
    failsInARow_ = 0;
    has_ = true;
    lastGood_ = nowMs;
    n_++;
    sumT_ += t;
    sumRh_ += rh;
    return;
  }
  if (nowMs - started_ < kPeriodMs) return;
  started_ = nowMs;
  if (link_.command(core::kSht40MeasureHigh)) measuring_ = true;
  else fail();
}

void Sht40Driver::takeInto(core::PmsAverage& out) {
  out.climate_samples = n_;
  out.temp_c = n_ ? sumT_ / n_ : 0;
  out.rh = n_ ? sumRh_ / n_ : 0;
  n_ = 0;
  sumT_ = sumRh_ = 0;
}
