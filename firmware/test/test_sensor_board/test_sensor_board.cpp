// Logic used only by the custom sensor board (ESP32-C3): SHT40, sensor ID, restart/WiFi codes, certificate dates, and
// signed updates with a trial period. Host tests only: no board exists yet, so nothing here proves the hardware works.
#include <unity.h>

#include <algorithm>
#include <cstring>
#include <string>
#include <vector>

#include "device_id.h"
#include "esp32_compat.h"
#include "ota_slots.h"
#include "sht40.h"

using namespace core;

void setUp() {}
void tearDown() {}

// ---- SHT40 ----

static std::vector<uint8_t> reply(uint16_t t, uint16_t rh) {
  std::vector<uint8_t> r = {uint8_t(t >> 8), uint8_t(t), 0, uint8_t(rh >> 8), uint8_t(rh), 0};
  r[2] = sht40Crc(&r[0], 2);
  r[5] = sht40Crc(&r[3], 2);
  return r;
}

static void test_sht40_checksum() {
  const uint8_t beef[] = {0xBE, 0xEF};
  TEST_ASSERT_EQUAL_HEX8(0x92, sht40Crc(beef, 2));  // the datasheet's check value
  const uint8_t zero[] = {0, 0};
  TEST_ASSERT_EQUAL_HEX8(0x81, sht40Crc(zero, 2));
}

static void test_sht40_conversion() {
  TEST_ASSERT_FLOAT_WITHIN(0.001, -45, sht40TempC(0));
  TEST_ASSERT_FLOAT_WITHIN(0.001, 130, sht40TempC(65535));
  TEST_ASSERT_FLOAT_WITHIN(0.01, 25, sht40TempC(26214));  // 0x6666 = 40 % of full scale
  TEST_ASSERT_FLOAT_WITHIN(0.01, 50, sht40Rh(29360));     // (50+6)/125 of full scale
  TEST_ASSERT_FLOAT_WITHIN(0.001, 0, sht40Rh(0));         // -6 % is cropped
  TEST_ASSERT_FLOAT_WITHIN(0.001, 100, sht40Rh(65535));   // 119 % is cropped
}

static void test_sht40_decode_rejects_bad_answers() {
  float t = -1, rh = -1;
  auto r = reply(26214, 29360);
  TEST_ASSERT_TRUE(sht40Decode(r.data(), t, rh));
  TEST_ASSERT_FLOAT_WITHIN(0.01, 25, t);
  TEST_ASSERT_FLOAT_WITHIN(0.01, 50, rh);
  for (int i = 0; i < 6; i++) {  // any damaged byte is caught, in either half
    auto bad = r;
    bad[i] ^= 0x10;
    TEST_ASSERT_FALSE(sht40Decode(bad.data(), t, rh));
  }
  TEST_ASSERT_FALSE(sht40Decode(reply(65535, 29360).data(), t, rh));  // 130 C: the server would refuse the upload
  TEST_ASSERT_FALSE(sht40Decode(reply(0, 29360).data(), t, rh));      // -45 C
}

class MockSht : public Sht40Link {
 public:
  bool present = true;
  std::vector<uint8_t> answer = reply(26214, 29360);
  std::vector<uint8_t> commands;
  void begin() override {}
  bool command(uint8_t c) override {
    commands.push_back(c);
    return present;
  }
  bool read(uint8_t* b, size_t n) override {
    if (!present) return false;
    memcpy(b, answer.data(), n);
    return true;
  }
};

static void run(Sht40Driver& d, uint32_t from, uint32_t to) {
  for (uint32_t t = from; t < to; t += 5) d.poll(t);
}

static void test_sht40_driver_averages_and_recovers() {
  MockSht m;
  Sht40Driver d(m);
  d.begin(0);
  run(d, 0, 20100);  // measurements at 5, 10, 15 and 20 s
  PmsAverage a;
  d.takeInto(a);
  TEST_ASSERT_EQUAL(4, a.climate_samples);
  TEST_ASSERT_FLOAT_WITHIN(0.01, 25, a.temp_c);
  TEST_ASSERT_FLOAT_WITHIN(0.01, 50, a.rh);
  TEST_ASSERT_TRUE(d.healthy(20100));

  // Sensor stops answering: no made-up values, errors counted, soft reset after 3 failures in a row.
  m.present = false;
  m.commands.clear();
  run(d, 20100, 60100);
  d.takeInto(a);
  TEST_ASSERT_EQUAL(0, a.climate_samples);  // uploaded as null
  TEST_ASSERT_EQUAL(8, d.errors());
  TEST_ASSERT_FALSE(d.healthy(60100));
  int resets = 0;
  for (uint8_t c : m.commands) resets += c == kSht40SoftReset;
  TEST_ASSERT_EQUAL(2, resets);

  m.present = true;
  run(d, 60100, 65200);
  d.takeInto(a);
  TEST_ASSERT_EQUAL(1, a.climate_samples);
  TEST_ASSERT_TRUE(d.healthy(65200));
}

static void test_sht40_driver_waits_for_the_measurement_and_survives_the_clock_wrap() {
  MockSht m;
  Sht40Driver d(m);
  uint32_t t0 = 0xFFFFFF00u;  // millis() wraps to 0 after 49 days
  d.begin(t0);
  d.poll(t0 + 5000);  // measure
  d.poll(t0 + 5009);  // too early to read
  PmsAverage a;
  d.takeInto(a);
  TEST_ASSERT_EQUAL(0, a.climate_samples);
  d.poll(t0 + 5010);
  d.takeInto(a);
  TEST_ASSERT_EQUAL(1, a.climate_samples);
}

// ---- Sensor ID and codes ----

static void test_id_from_mac() {
  const uint8_t mac[6] = {0x34, 0x85, 0x18, 0x01, 0x02, 0x03};
  TEST_ASSERT_EQUAL_UINT32(0x18010203u, esp32::chipNumber(mac));
  char buf[24];
  formatEsp32DeviceId(esp32::chipNumber(mac), buf, sizeof buf);
  TEST_ASSERT_EQUAL_STRING("esp32-402719235", buf);
  formatEsp32DeviceId(0xFFFFFFFFu, buf, sizeof buf);
  TEST_ASSERT_EQUAL_STRING("esp32-4294967295", buf);  // 10 digits, the most the server accepts
  formatDeviceId(11001626, buf, sizeof buf);
  TEST_ASSERT_EQUAL_STRING("esp8266-11001626", buf);  // v1 kits keep their IDs
}

static void test_reset_codes_match_the_esp8266_meanings() {
  TEST_ASSERT_EQUAL(0, esp32::resetCode(1));
  TEST_ASSERT_EQUAL(1, esp32::resetCode(5));
  TEST_ASSERT_EQUAL(2, esp32::resetCode(4));
  TEST_ASSERT_EQUAL(3, esp32::resetCode(6));
  TEST_ASSERT_EQUAL(4, esp32::resetCode(3));
  TEST_ASSERT_EQUAL(7, esp32::resetCode(9));
  TEST_ASSERT_EQUAL(99, esp32::resetCode(0));
  TEST_ASSERT_EQUAL(99, esp32::resetCode(77));
  TEST_ASSERT_EQUAL_STRING("Brownout", esp32::resetName(9));
}

static void test_wifi_password_refused() {
  for (int r : {14, 15, 202, 204}) TEST_ASSERT_TRUE(esp32::wifiAuthFailure(r));
  for (int r : {1, 8, 200, 201, 205}) TEST_ASSERT_FALSE(esp32::wifiAuthFailure(r));  // left, lost, not found...
}

static void test_certificate_dates() {
  esp32::CertTime from{2026, 6, 1, 0, 0, 0}, to{2027, 6, 1, 0, 0, 0};
  TEST_ASSERT_TRUE(esp32::certDatesValid(from, to, {2026, 12, 23, 12, 0, 0}));
  TEST_ASSERT_TRUE(esp32::certDatesValid(from, to, from));
  TEST_ASSERT_TRUE(esp32::certDatesValid(from, to, to));
  TEST_ASSERT_FALSE(esp32::certDatesValid(from, to, {2026, 5, 31, 23, 59, 59}));  // not valid yet
  TEST_ASSERT_FALSE(esp32::certDatesValid(from, to, {2027, 6, 1, 0, 0, 1}));      // expired
  TEST_ASSERT_FALSE(esp32::certDatesValid(from, to, {1970, 1, 1, 0, 0, 0}));      // clock never set
}

// ---- Updates ----

static void test_only_this_boards_images() {
  OtaManifest m;
  m.path = "/fw/esp32c3/prosefire-sensor-board-0.8.1.bin.signed";
  m.size = 1000000;
  TEST_ASSERT_TRUE(slotImageOk(m));
  m.path = "/fw/prosefire-0.8.1.bin.signed";  // the ESP8266's
  TEST_ASSERT_FALSE(slotImageOk(m));
  m.path = "/fw/esp32c3/x";
  m.size = kSlotSize;
  TEST_ASSERT_TRUE(slotImageOk(m));
  m.size = kSlotSize + 1;
  TEST_ASSERT_FALSE(slotImageOk(m));
  m.size = kSlotSignatureBlock;  // only a signature, no firmware
  TEST_ASSERT_FALSE(slotImageOk(m));
}

static void test_signed_image_is_split_the_same_for_any_chunk_size() {
  std::vector<uint8_t> img(3000 + kSlotSignatureBlock);
  for (size_t i = 0; i < img.size(); i++) img[i] = static_cast<uint8_t>(i * 7 + i / 256);
  uint8_t want[32];
  Sha256 s;
  s.update(img.data(), 3000);
  s.finish(want);
  for (size_t chunk : {1u, 7u, 512u, 1024u, 3000u, 3512u}) {
    SignedImage si(img.size());
    for (size_t at = 0; at < img.size(); at += chunk) {
      TEST_ASSERT_FALSE(si.complete());
      si.feed(&img[at], std::min(chunk, img.size() - at));
    }
    TEST_ASSERT_TRUE(si.complete());
    uint8_t got[32];
    si.finish(got);
    TEST_ASSERT_EQUAL_HEX8_ARRAY(want, got, 32);
    TEST_ASSERT_EQUAL_HEX8_ARRAY(&img[3000], si.signature(), kSlotSignatureBlock);
  }
}

static void test_signed_image_never_complete_when_short_or_long() {
  std::vector<uint8_t> d(2000, 1);
  SignedImage shortImg(2001);
  shortImg.feed(d.data(), 2000);
  TEST_ASSERT_FALSE(shortImg.complete());
  SignedImage longImg(1999);
  longImg.feed(d.data(), 2000);
  TEST_ASSERT_FALSE(longImg.complete());
  SignedImage noBody(kSlotSignatureBlock);
  noBody.feed(d.data(), kSlotSignatureBlock);
  TEST_ASSERT_FALSE(noBody.complete());
}

static void test_failed_updates() {
  for (int e : {5, 8, 14}) TEST_ASSERT_EQUAL(12, slotFailureCode(e));  // too big, not firmware, bad signature: never
  for (int e : {0, 1, 3, 6}) TEST_ASSERT_EQUAL(0, slotFailureCode(e));  // network or flash trouble: try again
  OtaFailures f;
  f.record("/fw/esp32c3/a:1", slotFailureCode(14));
  TEST_ASSERT_TRUE(f.blocks("/fw/esp32c3/a:1"));
}

static void test_a_version_that_never_works_is_tried_three_times() {
  TrialLog t;
  uint32_t now = 1798000000u;
  for (int i = 0; i < kTrialMax; i++) {
    TEST_ASSERT_FALSE(t.blocks("a", now));
    t.started("a", now);
    TrialLog afterRestart;  // the old version reads the file after going back
    afterRestart.fromRecord(t.toRecord());
    t = afterRestart;
    TEST_ASSERT_TRUE(t.blocks("a", now + 3600));  // not again on the same day: one outage must not use up all tries
    now += 24 * 3600;
  }
  TEST_ASSERT_TRUE(t.blocks("a", now + 365u * 24 * 3600));
  TEST_ASSERT_FALSE(t.blocks("b", now));  // a newer version gets its own tries
  t.started("b", now);
  TEST_ASSERT_EQUAL(1, t.tries);
  TEST_ASSERT_FALSE(trialExpired(kTrialMs - 1));
  TEST_ASSERT_TRUE(trialExpired(kTrialMs));
}

int main(int, char**) {
  UNITY_BEGIN();
  RUN_TEST(test_sht40_checksum);
  RUN_TEST(test_sht40_conversion);
  RUN_TEST(test_sht40_decode_rejects_bad_answers);
  RUN_TEST(test_sht40_driver_averages_and_recovers);
  RUN_TEST(test_sht40_driver_waits_for_the_measurement_and_survives_the_clock_wrap);
  RUN_TEST(test_id_from_mac);
  RUN_TEST(test_reset_codes_match_the_esp8266_meanings);
  RUN_TEST(test_wifi_password_refused);
  RUN_TEST(test_certificate_dates);
  RUN_TEST(test_only_this_boards_images);
  RUN_TEST(test_signed_image_is_split_the_same_for_any_chunk_size);
  RUN_TEST(test_signed_image_never_complete_when_short_or_long);
  RUN_TEST(test_failed_updates);
  RUN_TEST(test_a_version_that_never_works_is_tried_three_times);
  return UNITY_END();
}
