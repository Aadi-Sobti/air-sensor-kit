#include <unity.h>

#include <cstring>
#include <vector>

#include "fake_pms.h"
#include "pms5003.h"

using namespace core;

void setUp() {}
void tearDown() {}

// Hand-picked clean-air values; checksum computed per the datasheet by encodePmsFrame.
static PmsFrame sample() {
  PmsFrame f{};
  f.pm1_cf1 = 5; f.pm25_cf1 = 9; f.pm10_cf1 = 12;
  f.pm1_atm = 5; f.pm25_atm = 9; f.pm10_atm = 12;
  const uint16_t c[6] = {1500, 450, 80, 10, 2, 1};
  for (int i = 0; i < 6; i++) f.counts[i] = c[i];
  return f;
}

static int feedAll(PmsParser& p, const uint8_t* b, size_t n, std::vector<PmsFrame>* frames = nullptr) {
  int got = 0;
  PmsFrame f{};
  for (size_t i = 0; i < n; i++) {
    if (p.feed(b[i], f)) {
      got++;
      if (frames) frames->push_back(f);
    }
  }
  return got;
}

static void test_encode_matches_datasheet_layout() {
  uint8_t b[32];
  encodePmsFrame(sample(), b);
  TEST_ASSERT_EQUAL_HEX8(0x42, b[0]);
  TEST_ASSERT_EQUAL_HEX8(0x4D, b[1]);
  TEST_ASSERT_EQUAL_UINT8(0, b[2]);
  TEST_ASSERT_EQUAL_UINT8(28, b[3]);
  TEST_ASSERT_EQUAL_UINT8(9, b[4 + 3]);   // data2 low = PM2.5 CF=1
  TEST_ASSERT_EQUAL_UINT8(0x05, b[4 + 12]);  // data7 high: 1500 = 0x05DC
  TEST_ASSERT_EQUAL_UINT8(0xDC, b[4 + 13]);
  uint16_t s = 0;
  for (int i = 0; i < 30; i++) s += b[i];
  TEST_ASSERT_EQUAL_UINT16(s, (b[30] << 8) | b[31]);
}

static void test_good_frame_decodes_all_fields() {
  uint8_t b[32];
  encodePmsFrame(sample(), b);
  PmsParser p;
  std::vector<PmsFrame> fr;
  TEST_ASSERT_EQUAL_INT(1, feedAll(p, b, 32, &fr));
  TEST_ASSERT_EQUAL_UINT16(9, fr[0].pm25_cf1);
  TEST_ASSERT_EQUAL_UINT16(12, fr[0].pm10_atm);
  TEST_ASSERT_EQUAL_UINT16(1500, fr[0].counts[0]);
  TEST_ASSERT_EQUAL_UINT16(1, fr[0].counts[5]);
  TEST_ASSERT_EQUAL_UINT32(1, p.stats().frames_ok);
  TEST_ASSERT_EQUAL_UINT32(0, p.stats().checksum_errors);
  PmsFrame d{};
  TEST_ASSERT_TRUE(decodePmsFrame(b, 32, d));
  TEST_ASSERT_EQUAL_UINT16(450, d.counts[1]);
}

static void test_bad_checksum_dropped_and_counted_then_recovers() {
  uint8_t b[64];
  encodePmsFrame(sample(), b);
  b[31] ^= 0x01;
  encodePmsFrame(sample(), b + 32);
  PmsParser p;
  TEST_ASSERT_EQUAL_INT(1, feedAll(p, b, 64));
  TEST_ASSERT_EQUAL_UINT32(1, p.stats().checksum_errors);
  TEST_ASSERT_EQUAL_UINT32(1, p.stats().frames_ok);
  PmsFrame d{};
  TEST_ASSERT_FALSE(decodePmsFrame(b, 32, d));
}

static void test_garbage_before_frame_is_skipped() {
  uint8_t b[40] = {0x00, 0x42, 0x13, 0x4D, 0xFF, 0x42, 0x42, 0x10};
  encodePmsFrame(sample(), b + 8);
  PmsParser p;
  TEST_ASSERT_EQUAL_INT(1, feedAll(p, b, 40));
  TEST_ASSERT_EQUAL_UINT32(0, p.stats().checksum_errors);
  TEST_ASSERT_TRUE(p.stats().bytes_discarded >= 7);
}

static void test_bad_length_resyncs() {
  uint8_t b[36] = {0x42, 0x4D, 0x00, 0x99};
  encodePmsFrame(sample(), b + 4);
  PmsParser p;
  TEST_ASSERT_EQUAL_INT(1, feedAll(p, b, 36));
  TEST_ASSERT_EQUAL_UINT32(1, p.stats().length_errors);
}

static void test_dropped_byte_finds_next_header_inside_broken_frame() {
  // First frame loses 10 bytes in the middle (SoftwareSerial overrun); the next frame starts inside
  // what the parser thinks is still frame 1. It must still be found.
  uint8_t a[32], c[32], s[54];
  encodePmsFrame(sample(), a);
  PmsFrame f2 = sample();
  f2.pm25_cf1 = 77;
  encodePmsFrame(f2, c);
  memcpy(s, a, 22);  // truncated frame 1
  memcpy(s + 22, c, 32);
  PmsParser p;
  std::vector<PmsFrame> fr;
  TEST_ASSERT_EQUAL_INT(1, feedAll(p, s, sizeof s, &fr));
  TEST_ASSERT_EQUAL_UINT16(77, fr[0].pm25_cf1);
  TEST_ASSERT_EQUAL_UINT32(1, p.stats().checksum_errors);
}

static void test_partial_frame_waits_then_completes() {
  uint8_t b[32];
  encodePmsFrame(sample(), b);
  PmsParser p;
  TEST_ASSERT_EQUAL_INT(0, feedAll(p, b, 17));
  TEST_ASSERT_TRUE(p.midFrame());
  TEST_ASSERT_EQUAL_INT(1, feedAll(p, b + 17, 15));
  TEST_ASSERT_FALSE(p.midFrame());
}

static void test_reset_drops_partial_frame() {
  uint8_t b[64];
  encodePmsFrame(sample(), b);
  encodePmsFrame(sample(), b + 32);
  PmsParser p;
  feedAll(p, b, 20);
  p.reset();
  TEST_ASSERT_EQUAL_INT(1, feedAll(p, b + 32, 32));
  TEST_ASSERT_EQUAL_UINT32(0, p.stats().checksum_errors);
}

static void test_short_ack_frame_is_ignored_not_an_error() {
  uint8_t b[40] = {0x42, 0x4D, 0x00, 0x04, 0xE1, 0x00};
  uint16_t s = 0;
  for (int i = 0; i < 6; i++) s += b[i];
  b[6] = s >> 8;
  b[7] = s & 0xFF;
  encodePmsFrame(sample(), b + 8);
  PmsParser p;
  TEST_ASSERT_EQUAL_INT(1, feedAll(p, b, 40));
  TEST_ASSERT_EQUAL_UINT32(1, p.stats().short_frames);
  TEST_ASSERT_EQUAL_UINT32(0, p.stats().checksum_errors + p.stats().length_errors);
}

static void test_commands_match_datasheet() {
  // 0x42 0x4D CMD DATAH DATAL LRCH LRCL; LRC = sum of preceding bytes (datasheet Appendix II)
  struct { PmsCommand c; uint8_t want[7]; } cases[] = {
      {PmsCommand::kRead, {0x42, 0x4D, 0xE2, 0x00, 0x00, 0x01, 0x71}},
      {PmsCommand::kPassiveMode, {0x42, 0x4D, 0xE1, 0x00, 0x00, 0x01, 0x70}},
      {PmsCommand::kActiveMode, {0x42, 0x4D, 0xE1, 0x00, 0x01, 0x01, 0x71}},
      {PmsCommand::kSleep, {0x42, 0x4D, 0xE4, 0x00, 0x00, 0x01, 0x73}},
      {PmsCommand::kWake, {0x42, 0x4D, 0xE4, 0x00, 0x01, 0x01, 0x74}},
  };
  for (auto& tc : cases) {
    uint8_t out[7];
    buildPmsCommand(tc.c, out);
    TEST_ASSERT_EQUAL_HEX8_ARRAY(tc.want, out, 7);
  }
}

static void test_averager_warmup_discard_and_stats() {
  PmsAverager avg(30000);
  avg.markWake(1000);
  PmsFrame f = sample();
  TEST_ASSERT_FALSE(avg.add(f, 1000));
  TEST_ASSERT_FALSE(avg.add(f, 30999));
  TEST_ASSERT_EQUAL_UINT32(2, avg.warmupDiscards());
  f.pm25_cf1 = 10; f.pm25_atm = 10;
  TEST_ASSERT_TRUE(avg.add(f, 31000));
  f.pm25_cf1 = 20; f.pm25_atm = 18;
  TEST_ASSERT_TRUE(avg.add(f, 33000));
  f.pm25_cf1 = 6; f.pm25_atm = 6;
  TEST_ASSERT_TRUE(avg.add(f, 35000));
  PmsAverage a;
  avg.take(a);
  TEST_ASSERT_EQUAL_UINT16(3, a.samples);
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 12.0f, a.pm25_cf1);
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 11.333f, a.pm25_atm);
  TEST_ASSERT_EQUAL_UINT16(6, a.pm25_cf1_min);
  TEST_ASSERT_EQUAL_UINT16(20, a.pm25_cf1_max);
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 1500.0f, a.counts[0]);
  avg.take(a);
  TEST_ASSERT_EQUAL_UINT16(0, a.samples);
}

static void test_averager_warmup_across_millis_wrap() {
  PmsAverager avg(30000);
  avg.markWake(0xFFFFF000u);  // ~4 s before millis() wraps
  TEST_ASSERT_FALSE(avg.add(sample(), 0x00000100u));  // ~4.3 s after wake
  TEST_ASSERT_TRUE(avg.add(sample(), 0xFFFFF000u + 30000u));
}

static void test_no_wake_means_no_discard() {
  PmsAverager avg;
  TEST_ASSERT_TRUE(avg.add(sample(), 5));
}

static void test_fake_stream_parses_with_expected_errors_and_spikes() {
  FakePmsOptions o;
  o.seed = 7;
  FakePms fake(o);
  PmsParser p;
  uint8_t buf[FakePms::kMaxBurst];
  int frames = 0, corrupt = 0, spikeFrames = 0, mismatches = 0;
  for (int i = 0; i < 1200; i++) {
    size_t n = fake.nextBurst(buf);
    std::vector<PmsFrame> fr;
    int got = feedAll(p, buf, n, &fr);
    if (fake.lastWasCorrupted()) {
      corrupt++;
      TEST_ASSERT_EQUAL_INT(0, got);
    } else {
      TEST_ASSERT_EQUAL_INT(1, got);
      frames++;
      if (fr[0].pm25_cf1 != fake.lastFrame().pm25_cf1) mismatches++;
      if (fr[0].pm25_cf1 > 100) spikeFrames++;
    }
  }
  TEST_ASSERT_EQUAL_INT(0, mismatches);
  TEST_ASSERT_TRUE(corrupt > 5 && corrupt < 60);
  TEST_ASSERT_EQUAL_UINT32(static_cast<uint32_t>(corrupt), p.stats().checksum_errors);
  TEST_ASSERT_EQUAL_UINT32(static_cast<uint32_t>(frames), p.stats().frames_ok);
  TEST_ASSERT_TRUE(spikeFrames > 80);  // 2 cycles x 60 spike frames, minus corrupted ones
  TEST_ASSERT_TRUE(p.stats().bytes_discarded > 0);  // garbage bursts happened
}

static void test_fake_is_deterministic() {
  FakePms a, b;
  uint8_t x[FakePms::kMaxBurst], y[FakePms::kMaxBurst];
  for (int i = 0; i < 50; i++) {
    size_t n = a.nextBurst(x);
    TEST_ASSERT_EQUAL_UINT(n, b.nextBurst(y));
    TEST_ASSERT_EQUAL_UINT8_ARRAY(x, y, n);
  }
}

// ---------- PMS5003T (temperature + humidity in data 11/12; PMS5003T spec V1.1, appendix A) ----------

// A PMS5003T frame built byte by byte from the spec's table (not with encodePmsFrame), so the offsets are checked
// independently: data N starts at byte 4 + 2*(N-1), big-endian; checksum = sum of bytes 0..29.
static void buildTFrame(uint8_t b[32], uint16_t temp10raw, uint16_t rh10) {
  const uint16_t words[13] = {5, 9, 12, 5, 9, 12, 1500, 450, 80, 10, temp10raw, rh10, 0x8000};
  b[0] = 0x42; b[1] = 0x4D; b[2] = 0x00; b[3] = 28;
  for (int i = 0; i < 13; i++) {
    b[4 + 2 * i] = static_cast<uint8_t>(words[i] >> 8);
    b[5 + 2 * i] = static_cast<uint8_t>(words[i] & 0xFF);
  }
  uint16_t s = 0;
  for (int i = 0; i < 30; i++) s = static_cast<uint16_t>(s + b[i]);
  b[30] = static_cast<uint8_t>(s >> 8);
  b[31] = static_cast<uint8_t>(s & 0xFF);
}

static void test_t_frame_temperature_and_humidity_scaling() {
  uint8_t b[32];
  buildTFrame(b, 235, 512);  // 23.5 C, 51.2 %
  PmsFrame f{};
  TEST_ASSERT_TRUE(decodePmsFrame(b, 32, f));  // same length + checksum rules as the PMS5003
  TEST_ASSERT_EQUAL_UINT16(9, f.pm25_cf1);
  TEST_ASSERT_EQUAL_UINT16(10, f.counts[3]);  // data 10: >2.5 um is still a count on the T model
  TEST_ASSERT_EQUAL_HEX8(0x80, f.version);    // data 13 high byte
  TEST_ASSERT_EQUAL_HEX8(0x00, f.error_code);
  int16_t t = 0;
  uint16_t h = 0;
  TEST_ASSERT_TRUE(pmsClimate(f, PmsModel::kPms5003T, t, h));
  TEST_ASSERT_EQUAL_INT16(235, t);
  TEST_ASSERT_EQUAL_UINT16(512, h);
  TEST_ASSERT_EQUAL_UINT(4, pmsCountBins(PmsModel::kPms5003T));
  TEST_ASSERT_EQUAL_STRING("pms5003t", pmsModelName(PmsModel::kPms5003T));
}

static void test_t_frame_negative_temperature_is_twos_complement() {
  uint8_t b[32];
  buildTFrame(b, static_cast<uint16_t>(-57), 880);  // -5.7 C = 0xFFC7
  TEST_ASSERT_EQUAL_HEX8(0xFF, b[24]);
  TEST_ASSERT_EQUAL_HEX8(0xC7, b[25]);
  PmsFrame f{};
  TEST_ASSERT_TRUE(decodePmsFrame(b, 32, f));
  int16_t t = 0;
  uint16_t h = 0;
  TEST_ASSERT_TRUE(pmsClimate(f, PmsModel::kPms5003T, t, h));
  TEST_ASSERT_EQUAL_INT16(-57, t);
  PmsAverager avg(0, PmsModel::kPms5003T);
  TEST_ASSERT_TRUE(avg.add(f, 1));
  buildTFrame(b, static_cast<uint16_t>(-63), 900);
  TEST_ASSERT_TRUE(decodePmsFrame(b, 32, f));
  TEST_ASSERT_TRUE(avg.add(f, 2));
  PmsAverage a;
  avg.take(a);
  TEST_ASSERT_EQUAL_UINT16(2, a.climate_samples);
  TEST_ASSERT_FLOAT_WITHIN(0.001f, -6.0f, a.temp_c);
  TEST_ASSERT_FLOAT_WITHIN(0.001f, 89.0f, a.rh);
}

static void test_t_implausible_or_empty_values_are_dropped_not_pm() {
  PmsAverager avg(0, PmsModel::kPms5003T);
  uint8_t b[32];
  PmsFrame f{};
  int16_t t;
  uint16_t h;
  buildTFrame(b, 1200, 500);  // 120 C: impossible
  decodePmsFrame(b, 32, f);
  TEST_ASSERT_FALSE(pmsClimate(f, PmsModel::kPms5003T, t, h));
  TEST_ASSERT_TRUE(avg.add(f, 1));  // PM still counts
  buildTFrame(b, 200, 1001);  // 100.1 %: impossible
  decodePmsFrame(b, 32, f);
  TEST_ASSERT_TRUE(avg.add(f, 2));
  buildTFrame(b, static_cast<uint16_t>(-401), 500);  // below -40 C
  decodePmsFrame(b, 32, f);
  TEST_ASSERT_TRUE(avg.add(f, 3));
  buildTFrame(b, 0, 0);  // empty reading
  decodePmsFrame(b, 32, f);
  TEST_ASSERT_TRUE(avg.add(f, 4));
  buildTFrame(b, 0, 300);  // exactly 0.0 C is a real temperature
  decodePmsFrame(b, 32, f);
  TEST_ASSERT_TRUE(avg.add(f, 5));
  buildTFrame(b, 850, 1000);  // the range edges are allowed
  decodePmsFrame(b, 32, f);
  TEST_ASSERT_TRUE(pmsClimate(f, PmsModel::kPms5003T, t, h));
  PmsAverage a;
  avg.take(a);
  TEST_ASSERT_EQUAL_UINT16(5, a.samples);
  TEST_ASSERT_EQUAL_UINT16(1, a.climate_samples);
  TEST_ASSERT_FLOAT_WITHIN(0.001f, 0.0f, a.temp_c);
  TEST_ASSERT_FLOAT_WITHIN(0.001f, 30.0f, a.rh);
  TEST_ASSERT_EQUAL_UINT32(4, avg.climateRejects());
  TEST_ASSERT_EQUAL_UINT8(4, a.count_bins);
  // The next interval starts clean: no usable frames -> unavailable.
  buildTFrame(b, 0, 0);
  decodePmsFrame(b, 32, f);
  avg.add(f, 6);
  avg.take(a);
  TEST_ASSERT_EQUAL_UINT16(0, a.climate_samples);
}

static void test_plain_model_ignores_data_11_12_and_keeps_six_bins() {
  uint8_t b[32];
  buildTFrame(b, 235, 512);  // on a plain PMS5003 these words are the >5.0 / >10 um counts
  PmsFrame f{};
  TEST_ASSERT_TRUE(decodePmsFrame(b, 32, f));
  int16_t t = 0;
  uint16_t h = 0;
  TEST_ASSERT_FALSE(pmsClimate(f, PmsModel::kPms5003, t, h));
  PmsAverager avg;  // default model: plain PMS5003
  TEST_ASSERT_TRUE(avg.add(f, 1));
  PmsAverage a;
  avg.take(a);
  TEST_ASSERT_EQUAL_UINT16(0, a.climate_samples);
  TEST_ASSERT_EQUAL_UINT8(6, a.count_bins);
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 235.0f, a.counts[4]);
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 512.0f, a.counts[5]);
  TEST_ASSERT_EQUAL_UINT32(0, avg.climateRejects());
  TEST_ASSERT_EQUAL_STRING("pms5003", pmsModelName(PmsModel::kPms5003));
}

static void test_fake_t_model_round_trips_through_parser_and_averager() {
  FakePmsOptions o;
  o.model = PmsModel::kPms5003T;
  o.baseTemp10 = -55;  // a cold night
  o.baseRh10 = 820;
  o.badChecksumEvery = 0;
  FakePms fake(o);
  PmsParser p;
  PmsAverager avg(0, PmsModel::kPms5003T);
  uint8_t buf[FakePms::kMaxBurst];
  for (int i = 0; i < 60; i++) {
    size_t n = fake.nextBurst(buf);
    std::vector<PmsFrame> fr;
    TEST_ASSERT_EQUAL_INT(1, feedAll(p, buf, n, &fr));
    avg.add(fr[0], static_cast<uint32_t>(i + 1));
  }
  PmsAverage a;
  avg.take(a);
  TEST_ASSERT_EQUAL_UINT16(60, a.climate_samples);
  TEST_ASSERT_FLOAT_WITHIN(0.31f, -5.5f, a.temp_c);
  TEST_ASSERT_FLOAT_WITHIN(1.01f, 82.0f, a.rh);
  TEST_ASSERT_EQUAL_UINT32(0, avg.climateRejects());
}

static void test_encode_round_trips_data_13() {
  PmsFrame f = sample();
  f.version = 0x97;
  f.error_code = 0x02;
  uint8_t b[32];
  encodePmsFrame(f, b);
  PmsFrame g{};
  TEST_ASSERT_TRUE(decodePmsFrame(b, 32, g));
  TEST_ASSERT_EQUAL_HEX8(0x97, g.version);
  TEST_ASSERT_EQUAL_HEX8(0x02, g.error_code);
}

int main(int, char**) {
  UNITY_BEGIN();
  RUN_TEST(test_encode_matches_datasheet_layout);
  RUN_TEST(test_good_frame_decodes_all_fields);
  RUN_TEST(test_bad_checksum_dropped_and_counted_then_recovers);
  RUN_TEST(test_garbage_before_frame_is_skipped);
  RUN_TEST(test_bad_length_resyncs);
  RUN_TEST(test_dropped_byte_finds_next_header_inside_broken_frame);
  RUN_TEST(test_partial_frame_waits_then_completes);
  RUN_TEST(test_reset_drops_partial_frame);
  RUN_TEST(test_short_ack_frame_is_ignored_not_an_error);
  RUN_TEST(test_commands_match_datasheet);
  RUN_TEST(test_averager_warmup_discard_and_stats);
  RUN_TEST(test_averager_warmup_across_millis_wrap);
  RUN_TEST(test_no_wake_means_no_discard);
  RUN_TEST(test_fake_stream_parses_with_expected_errors_and_spikes);
  RUN_TEST(test_fake_is_deterministic);
  RUN_TEST(test_t_frame_temperature_and_humidity_scaling);
  RUN_TEST(test_t_frame_negative_temperature_is_twos_complement);
  RUN_TEST(test_t_implausible_or_empty_values_are_dropped_not_pm);
  RUN_TEST(test_plain_model_ignores_data_11_12_and_keeps_six_bins);
  RUN_TEST(test_fake_t_model_round_trips_through_parser_and_averager);
  RUN_TEST(test_encode_round_trips_data_13);
  return UNITY_END();
}
