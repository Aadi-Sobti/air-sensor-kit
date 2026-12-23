// Setup from the phone app over Bluetooth (custom sensor board only; docs/USER_FLOW.md Part 2, way C).
// Pure C++ (native-testable): the messages between app and sensor, what the sensor answers, and when Bluetooth is on.
// The radio and the encryption are in src/esp32c3/app_setup_ble.cpp. Everything here is already decrypted and comes from
// someone who knows the setup password on the sticker, but is still checked like the setup page's form.
//
// Message format 1 (the app has the same table; change both together):
//   request  = type (1 byte), then fields          field = tag (1 byte), length (1 byte), value
//   response = type (1 byte), status (1 byte), then fields
//   Unknown fields are ignored, so either side can add one later.
//   kHello    -> kFormat, kFirmware, kDeviceId, kPhase
//   kNetworks    [kFrom: first index wanted] [kRescan] -> kNetwork (signal as int8, 1 = has a password, name)...,
//                kNext if there are more, kScanning (0/1)
//   kSetup       kSsid, kPassword, kAddress, kZip, kIndoor (0/1) -> kOk = testing now; kInvalid + kBadField...; kBusy
//   kStatus   -> kPhase, kFailure when the phase is kFailed
#pragma once
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "portal.h"

namespace core {
namespace appsetup {

constexpr uint8_t kFormatVersion = 1;
// A Bluetooth value is at most 512 bytes and the encryption adds 16.
constexpr size_t kMaxMessage = 512 - 16;
constexpr size_t kMaxNetworks = 20;

enum Type : uint8_t { kHello = 1, kNetworks = 2, kSetup = 3, kStatus = 4 };
enum Status : uint8_t { kOk = 0, kMalformed = 1, kUnknownType = 2, kInvalid = 3, kBusy = 4 };
enum Tag : uint8_t {
  kFormat = 1, kFirmware = 2, kDeviceId = 3, kPhase = 4, kFailure = 5,
  kFrom = 16, kRescan = 17, kNetwork = 18, kNext = 19, kScanning = 20,
  kSsid = 32, kPassword = 33, kAddress = 34, kZip = 35, kIndoor = 36, kBadField = 37,
};
// kPageBusy / kPageDone: someone is setting this sensor up another way (setup page or USB), or just did.
enum class Phase : uint8_t { kIdle = 0, kTesting = 1, kSuccess = 2, kFailed = 3, kPageBusy = 4, kPageDone = 5 };
// 0-3 are improv::WifiFailure / netTestFailure(). kTaken: another way of setting up got there first.
enum class Failure : uint8_t { kWrongPassword = 0, kNotFound = 1, kConnectFailed = 2, kTimeout = 3, kTaken = 4 };

struct Field {
  uint8_t tag;
  std::string value;
};
bool parseFields(const uint8_t* data, size_t n, std::vector<Field>& out);
bool addField(std::string& msg, uint8_t tag, const std::string& value);  // false (unchanged) if it doesn't fit

// Overwrites the text before letting it go: these hold a WiFi password and a home address.
void wipe(std::string& s);
void wipe(portal::Form& f);

// The conversation. handle() runs on the Bluetooth task and the rest on the main loop; the caller holds a lock around
// every call. Nothing here is ever logged.
class Conversation {
 public:
  void begin(const std::string& firmware, const std::string& deviceId);
  ~Conversation() { forget(); }

  // One decrypted request in, one response out (always at least 2 bytes, at most kMaxMessage).
  std::string handle(const uint8_t* data, size_t n);

  // Main loop: what the app asked for.
  bool takeRescan();
  bool takeSetup(portal::Form& out);  // moves the form out; no copy of it stays here
  // Main loop: what is going on.
  void setNetworks(const std::vector<portal::Network>& nets, bool scanning);
  void setPhase(Phase p, Failure f = Failure::kConnectFailed);
  void forget();  // Bluetooth went off

  Phase phase() const { return phase_; }

 private:
  std::string hello() const;
  std::string networks(const std::vector<Field>& in);
  std::string setup(std::vector<Field>& in);
  std::string status() const;

  std::string firmware_, deviceId_;
  std::vector<portal::Network> nets_;
  bool scanning_ = false, rescan_ = false, submitted_ = false;
  portal::Form form_;
  Phase phase_ = Phase::kIdle;
  Failure failure_ = Failure::kConnectFailed;
};

// When Bluetooth is on: only while the sensor's setup WiFi is up (waiting for setup), and not while a phone is on that
// WiFi, so the setup page works exactly as it does without Bluetooth (one radio serves both). An app that is already
// connected isn't cut off. After the last phone leaves, wait a little: phones drop and rejoin.
constexpr uint32_t kAfterPhonesMs = 10000;
bool bluetoothWanted(bool setupWifiOn, int phonesOnWifi, uint32_t msSincePhones, bool appConnected);

// Keeps strangers in Bluetooth range from hogging the only connection or keeping the chip busy with password checks:
//  - a connection that hasn't proved the setup password within kProveMs is dropped, and so is one with
//    kMaxWrong wrong passwords, or one that was proved but has been silent for kIdleMs;
//  - after kMaxFailedInARow such connections, Bluetooth rests for kRestMs. The setup page and USB keep working.
class Guard {
 public:
  static constexpr uint32_t kProveMs = 30000, kIdleMs = 5UL * 60 * 1000, kRestMs = 60000;
  static constexpr int kMaxWrong = 3, kMaxFailedInARow = 5;

  void connected(uint32_t now);
  void disconnected(uint32_t now);
  void wrongPassword();
  void proved(uint32_t now);
  void request(uint32_t now);
  void stopped();  // Bluetooth was switched off on purpose: not a failed connection
  bool shouldDrop(uint32_t now) const;
  bool resting(uint32_t now);
  bool isConnected() const { return connected_; }
  bool isProved() const { return connected_ && proved_; }

 private:
  bool connected_ = false, proved_ = false, resting_ = false;
  int wrong_ = 0, failedInARow_ = 0;
  uint32_t since_ = 0, restSince_ = 0;
};

}  // namespace appsetup
}  // namespace core
