// Plantower PMS5003 protocol: frame parser, host commands, interval averaging. Pure C++ (native-testable).
//
// Source: Plantower "PMS5003 series data manual" v2.3 (2016), Appendix I (active-mode 32-byte frame) and
// Appendix II (passive-mode host protocol). Verified 2026-11-21 from
// https://www.aqmd.gov/docs/default-source/aq-spec/resources-page/plantower-pms5003-manual_v2-3.pdf
//  - 9600 bps, no parity, 1 stop bit.
//  - Frame: 0x42 0x4D, frame length (16-bit BE) = 2x13+2 = 28, 13 data words (BE), check code (16-bit BE)
//    = sum of all bytes from start character 1 through data 13 low byte.
//  - Data 1-3: PM1.0/PM2.5/PM10 CF=1; 4-6: PM1.0/PM2.5/PM10 atmospheric; 7-12: particle counts beyond
//    0.3/0.5/1.0/2.5/5.0/10 um per 0.1 L; 13 reserved.
//  - Host command: 0x42 0x4D CMD DATAH DATAL LRCH LRCL, LRC = sum of all preceding bytes.
//    CMD 0xE2 read (passive), 0xE1 mode (DATAL 0 passive / 1 active), 0xE4 sleep (DATAL 0) / wake (1).
//  - "Stable data should be got at least 30 seconds after the sensor wakeup" -> warm-up discard.
// Not in the datasheet but seen on real sensors: mode/sleep commands are answered with a short frame
// (length 4). We accept any checksum-valid short frame (length 4) and ignore it; it is not an error.
//
// PMS5003T (the "T" model: v1 kits, decision 2026-12-01). Source: Plantower "PMS5003T 产品规格书" (product
// specification) PTQ3007-2015 V1.1 (2019-11-06), section 13 "附录 A：主动式传输协议" (Appendix A, active-mode
// protocol) and section 14 "附录 B" (passive mode); checked 2026-12-01 from
// https://sensor360.org/files/uploads/pdf/091982fd5ade26c58f1a993fe98f3a73.pdf
//  - Same 32-byte frame, same header, same length (2x13+2 = 28), same checksum, same 9600 8N1 and same host
//    commands (0xE2/0xE1/0xE4) as the PMS5003, so the parser below is shared by both models.
//  - Data 1-6: PM exactly as on the PMS5003. Data 7-10: counts beyond 0.3/0.5/1.0/2.5 um per 0.1 L.
//  - Data 11: temperature, "real temperature = value / 10", deg C. Data 12: humidity, "real humidity = value / 10", %.
//    (On the PMS5003 these two words are the >5.0 and >10 um counts, so the T model has only 4 count bins.)
//  - Data 13: high byte = version number, low byte = error code (the PMS5003 manual calls data 13 "reserved").
//  - Section 4 table 1: temperature range 0~99 C, resolution 0.1 C, +-1.5 C; humidity 0~99 %, +-3 %; operating
//    -10~+60 C; max size 50x38x21 mm. Section 5: same 8-pin connector and pin order (VCC, GND, SET, RXD, TXD, RESET,
//    NC, NC). Section 11 drawing: same body, inlet/outlet and M2 mounting holes as the PMS5003 v2.3 manual's drawing.
//  - Signedness of data 11 is NOT stated (the spec range starts at 0 C). We read it as a signed 16-bit value
//    (two's complement), which is what ESPHome's pmsx003 component does (secondary source, read not copied:
//    https://github.com/esphome/esphome/blob/dev/esphome/components/pmsx003/pmsx003.cpp). UNVERIFIED below 0 C until
//    a real PMS5003T is checked in the cold.
//  - The frame has no model field, and the version byte in data 13 is not documented per model, so the model can't
//    be detected reliably from the data: it is chosen at build time (PMS_MODEL_T in src/config.h).
#pragma once
#include <cstddef>
#include <cstdint>

namespace core {

constexpr uint8_t kPmsStart1 = 0x42;
constexpr uint8_t kPmsStart2 = 0x4D;
constexpr uint16_t kPmsDataFrameLen = 28;  // 2x13 + 2
constexpr size_t kPmsFrameSize = 32;
constexpr uint32_t kPmsWarmupMs = 30000;
constexpr size_t kPmsCountBins = 6;  // >0.3, >0.5, >1.0, >2.5, >5.0, >10 um per 0.1 L (PMS5003)
constexpr size_t kPmsTCountBins = 4;  // PMS5003T: >0.3, >0.5, >1.0, >2.5 um (data 11/12 are temperature/humidity)

enum class PmsModel : uint8_t { kPms5003 = 0, kPms5003T = 1 };
const char* pmsModelName(PmsModel m);  // "pms5003" / "pms5003t" (the upload's pms_model)
size_t pmsCountBins(PmsModel m);       // 6 / 4

// Raw data words as they arrive. counts[] holds data 7-12 for both models; on the PMS5003T counts[4] and counts[5]
// are temperature and humidity (use pmsClimate()).
struct PmsFrame {
  uint16_t pm1_cf1, pm25_cf1, pm10_cf1;
  uint16_t pm1_atm, pm25_atm, pm10_atm;
  uint16_t counts[kPmsCountBins];
  uint8_t version, error_code;  // data 13 (PMS5003T spec; "reserved" in the PMS5003 manual)
};

// Plausible range for the PMS5003T's temperature/humidity (x10). Wider than the spec's 0~99 C so a cold night still
// counts; matches the backend's accepted range (temp_c -40..85, rh 0..100).
constexpr int16_t kPmsTempMin10 = -400, kPmsTempMax10 = 850;
constexpr uint16_t kPmsRhMax10 = 1000;
// Temperature (deg C x10, signed) and humidity (% x10) of a PMS5003T frame. False for the plain PMS5003, for values
// outside the plausible range, and for exactly 0.0 C with 0.0 % (an empty reading: real air is never 0 % RH).
bool pmsClimate(const PmsFrame& f, PmsModel m, int16_t& temp10, uint16_t& rh10);

struct PmsStats {
  uint32_t frames_ok = 0;
  uint32_t checksum_errors = 0;
  uint32_t length_errors = 0;
  uint32_t short_frames = 0;     // command acks (ignored)
  uint32_t bytes_discarded = 0;  // garbage skipped while looking for a header
  uint32_t partial_dropped = 0;  // frames cut short (gap/silence reset) and thrown away
};

// Byte-at-a-time parser. Resyncs after garbage, bad lengths, and bad checksums (re-scanning the bytes it
// had buffered, so a real header hidden inside a broken frame isn't lost). A partial frame simply waits
// for more bytes; call reset() after a long silence to drop it.
class PmsParser {
 public:
  // Returns true when a complete, checksum-valid data frame was decoded into `out`.
  bool feed(uint8_t b, PmsFrame& out);
  void reset() {
    if (len_ > 0) stats_.partial_dropped++;
    len_ = 0;
  }
  const PmsStats& stats() const { return stats_; }
  bool midFrame() const { return len_ > 0; }

 private:
  enum class Result { kNeedMore, kFrame, kShort, kBad };
  Result step(uint8_t b, PmsFrame& out);

  uint8_t buf_[kPmsFrameSize] = {};
  size_t len_ = 0;
  PmsStats stats_;
};

enum class PmsCommand : uint8_t { kRead, kPassiveMode, kActiveMode, kSleep, kWake };
constexpr size_t kPmsCommandSize = 7;
// Writes the 7-byte host command into out.
void buildPmsCommand(PmsCommand cmd, uint8_t out[kPmsCommandSize]);

// Decodes a full 32-byte data frame (header, length, checksum all checked). For tests and tools.
bool decodePmsFrame(const uint8_t* bytes, size_t n, PmsFrame& out);
// Encodes a frame (used by the fake sensor and tests). Writes 32 bytes.
void encodePmsFrame(const PmsFrame& f, uint8_t out[kPmsFrameSize]);

struct PmsAverage {
  uint16_t samples = 0;
  float pm1_cf1 = 0, pm25_cf1 = 0, pm10_cf1 = 0;
  float pm1_atm = 0, pm25_atm = 0, pm10_atm = 0;
  float counts[kPmsCountBins] = {};
  uint8_t count_bins = kPmsCountBins;  // valid entries in counts[] (4 on the PMS5003T)
  uint16_t pm25_cf1_min = 0, pm25_cf1_max = 0;
  uint16_t pm25_atm_min = 0, pm25_atm_max = 0;
  // PMS5003T only: mean temperature/humidity of the frames that had a plausible one (climate_samples of them).
  // climate_samples == 0 -> unavailable (sent as null).
  uint16_t climate_samples = 0;
  float temp_c = 0, rh = 0;
};

// Averages frames over an interval. Frames within kPmsWarmupMs of the last wake are discarded and counted.
// Times are millis() values; wrap-around safe.
class PmsAverager {
 public:
  explicit PmsAverager(uint32_t warmupMs = kPmsWarmupMs, PmsModel model = PmsModel::kPms5003)
      : warmupMs_(warmupMs), model_(model) {}
  void markWake(uint32_t nowMs) { wakeMs_ = nowMs; awake_ = true; }
  // Returns false if the frame was discarded (warm-up).
  bool add(const PmsFrame& f, uint32_t nowMs);
  // Copies the current average into out (samples == 0 if nothing was collected) and starts a new interval.
  void take(PmsAverage& out);
  uint32_t warmupDiscards() const { return warmupDiscards_; }
  // PMS5003T frames whose temperature/humidity was out of range or empty (PM still counted).
  uint32_t climateRejects() const { return climateRejects_; }
  uint16_t pending() const { return n_; }
  PmsModel model() const { return model_; }

 private:
  uint32_t warmupMs_;
  PmsModel model_;
  uint32_t climateRejects_ = 0;
  uint16_t nClimate_ = 0;
  int32_t sumTemp10_ = 0;
  uint32_t sumRh10_ = 0;
  uint32_t wakeMs_ = 0;
  bool awake_ = false;
  uint32_t warmupDiscards_ = 0;
  uint16_t n_ = 0;
  uint32_t sum_[6 + kPmsCountBins] = {};
  uint16_t min25cf_ = 0, max25cf_ = 0, min25atm_ = 0, max25atm_ = 0;
};

}  // namespace core
