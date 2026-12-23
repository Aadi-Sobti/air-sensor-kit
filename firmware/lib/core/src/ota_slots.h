// WiFi updates on the custom sensor board (ESP32-C3), on top of ota_policy.h. Pure C++ (native-testable).
// The flash has two update slots: the new version goes into the unused one, runs on trial, and is kept only after it
// has uploaded successfully. If it crashes, restarts, or can't upload in time, the sensor goes back to the old version.
//
// Signed image = firmware.bin + RSA-2048 signature (PSS, SHA-256, longest salt) + zero bytes up to 512: the format the
// ESP32 Arduino core's own checker expects. tools/ota_publish.py writes it. The ESP8266's format is different, and the
// two chips read different manifests, so neither is ever offered the other's image.
#pragma once
#include <cstddef>
#include <cstdint>
#include <string>

#include "kvstore.h"
#include "ota_policy.h"
#include "sha256.h"

namespace core {

constexpr const char* kSlotManifestPath = "/fw/esp32c3/manifest.json";
constexpr const char* kSlotImagePrefix = "/fw/esp32c3/";
constexpr size_t kSlotSignatureBlock = 512;
constexpr uint32_t kSlotSize = 0x1D0000;  // app0/app1 in firmware/partitions_sensor_board.csv

// The manifest names an image meant for this chip, with a size that can hold a signature and fits a slot.
bool slotImageOk(const OtaManifest& m);

// Our own check, separate from the updater's: hashes the image as it downloads (everything but the last 512 bytes) and
// keeps those last bytes, which hold the signature. The update is only finished if this signature verifies too. (The
// core's checker once skipped the check silently: arduino-esp32 issue 12422, fixed before the version we use.)
class SignedImage {
 public:
  explicit SignedImage(size_t totalSize) : total_(totalSize) {}
  void feed(const uint8_t* data, size_t n);
  bool complete() const { return total_ > kSlotSignatureBlock && pos_ == total_; }
  void finish(uint8_t hash[32]) { sha_.finish(hash); }  // once, after complete()
  const uint8_t* signature() const { return sig_; }     // kSlotSignatureBlock bytes

 private:
  size_t total_, pos_ = 0;
  Sha256 sha_;
  uint8_t sig_[kSlotSignatureBlock] = {};
};

// Updater.h error of the ESP32 core -> the ESP8266 codes that OtaFailures understands (12 = never try this image
// again, 0 = try again at the next daily check).
int slotFailureCode(int esp32UpdateError);

// How long a new version may run without a successful upload before the sensor goes back to the old one. Uploads come
// every 2.5 min and back off to about 15 min after failures, so this leaves room for a few tries.
constexpr uint32_t kTrialMs = 45UL * 60 * 1000;
constexpr int kTrialMax = 3;  // an outage can fail a good version, so try it up to 3 times...
constexpr uint32_t kTrialGapS = 20UL * 3600;  // ...on different days (going back restarts the sensor, which checks again)

// Kept in flash, because the old version has to know that the new one already failed.
struct TrialLog {
  std::string image;
  int tries = 0;
  uint32_t last = 0;  // unix time of the last try
  void started(const std::string& img, uint32_t nowS);
  bool blocks(const std::string& img, uint32_t nowS) const {
    return img == image && (tries >= kTrialMax || nowS - last < kTrialGapS);
  }
  KvRecord toRecord() const;
  void fromRecord(const KvRecord& r);
};

inline bool trialExpired(uint32_t uptimeMs) { return uptimeMs >= kTrialMs; }

}  // namespace core
