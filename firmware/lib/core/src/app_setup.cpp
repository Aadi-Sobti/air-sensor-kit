#include "app_setup.h"

#include <algorithm>
#include <map>

namespace core {
namespace appsetup {

bool parseFields(const uint8_t* data, size_t n, std::vector<Field>& out) {
  out.clear();
  size_t i = 0;
  while (i < n) {
    if (n - i < 2) return false;
    uint8_t tag = data[i], len = data[i + 1];
    i += 2;
    if (n - i < len) return false;
    out.push_back({tag, std::string(reinterpret_cast<const char*>(data + i), len)});
    i += len;
  }
  return true;
}

bool addField(std::string& msg, uint8_t tag, const std::string& value) {
  if (value.size() > 255 || msg.size() + 2 + value.size() > kMaxMessage) return false;
  msg += static_cast<char>(tag);
  msg += static_cast<char>(value.size());
  msg += value;
  return true;
}

static std::string byteValue(uint8_t b) { return std::string(1, static_cast<char>(b)); }

static std::string response(uint8_t type, Status s) { return byteValue(type) + byteValue(s); }

void wipe(std::string& s) {
  volatile char* p = s.empty() ? nullptr : &s[0];
  for (size_t i = 0; i < s.size(); i++) p[i] = 0;
  s.clear();
}

void wipe(portal::Form& f) {
  wipe(f.ssid);
  wipe(f.password);
  wipe(f.address);
  wipe(f.zip);
  f.indoor = false;
}

static void wipe(std::vector<Field>& fields) {
  for (Field& f : fields) wipe(f.value);
  fields.clear();
}

void Conversation::begin(const std::string& firmware, const std::string& deviceId) {
  firmware_ = firmware;
  deviceId_ = deviceId;
}

std::string Conversation::handle(const uint8_t* data, size_t n) {
  if (n == 0 || n > kMaxMessage) return response(0, kMalformed);
  uint8_t type = data[0];
  if (type < kHello || type > kStatus) return response(type, kUnknownType);
  std::vector<Field> in;
  std::string out;
  if (!parseFields(data + 1, n - 1, in)) {
    out = response(type, kMalformed);
  } else {
    switch (type) {
      case kHello: out = hello(); break;
      case kNetworks: out = networks(in); break;
      case kSetup: out = setup(in); break;
      default: out = status(); break;
    }
  }
  wipe(in);
  return out;
}

std::string Conversation::hello() const {
  std::string r = response(kHello, kOk);
  addField(r, kFormat, byteValue(kFormatVersion));
  addField(r, kFirmware, firmware_);
  addField(r, kDeviceId, deviceId_);
  addField(r, kPhase, byteValue(static_cast<uint8_t>(phase_)));
  return r;
}

std::string Conversation::networks(const std::vector<Field>& in) {
  size_t from = 0;
  for (const Field& f : in) {
    if (f.tag == kFrom && f.value.size() == 1) from = static_cast<uint8_t>(f.value[0]);
    // Not during a test: the scan and the test would fight over the radio.
    if (f.tag == kRescan && phase_ != Phase::kTesting && phase_ != Phase::kPageBusy) rescan_ = scanning_ = true;
  }
  std::string r = response(kNetworks, kOk);
  addField(r, kScanning, byteValue(scanning_ ? 1 : 0));
  for (size_t i = from; i < nets_.size(); i++) {
    const portal::Network& n = nets_[i];
    std::string v = byteValue(static_cast<uint8_t>(static_cast<int8_t>(std::max(-127, std::min(0, n.rssi)))));
    v += static_cast<char>(n.secure ? 1 : 0);
    v += n.ssid;
    // Keep 3 bytes for kNext, which tells the app where to go on.
    if (r.size() + 2 + v.size() + 3 > kMaxMessage) {
      addField(r, kNext, byteValue(static_cast<uint8_t>(i)));
      break;
    }
    addField(r, kNetwork, v);
  }
  return r;
}

static Tag fieldOf(portal::Key k) {
  switch (k) {
    case portal::kErrNeedSsid: return kSsid;
    case portal::kErrPwLength: return kPassword;
    case portal::kErrZip: return kZip;
    default: return kAddress;
  }
}

std::string Conversation::setup(std::vector<Field>& in) {
  if (submitted_ || phase_ == Phase::kTesting || phase_ == Phase::kPageBusy || phase_ == Phase::kPageDone ||
      phase_ == Phase::kSuccess) {
    return response(kSetup, kBusy);
  }
  std::map<std::string, std::string> f;
  bool haveWhere = false;
  for (Field& x : in) {
    const char* key = nullptr;
    switch (x.tag) {
      case kSsid: key = "net"; break;  // "net" keeps spaces at the ends, which are allowed in a network name
      case kPassword: key = "pass"; break;
      case kAddress: key = "address"; break;
      case kZip: key = "zip"; break;
      case kIndoor:
        if (x.value.size() != 1 || static_cast<uint8_t>(x.value[0]) > 1) break;
        haveWhere = true;
        f["where"] = x.value[0] ? "inside" : "outside";
        break;
      default: break;
    }
    // A zero byte would silently cut the text off later (C strings).
    if (key && x.value.find('\0') == std::string::npos) f[key] = x.value;
  }
  portal::Form form;
  std::vector<portal::Key> errors = portal::validate(f, form);
  for (auto& kv : f) wipe(kv.second);
  if (errors.empty() && haveWhere) {
    form_ = std::move(form);
    submitted_ = true;
    phase_ = Phase::kTesting;  // right away: the app may ask before the main loop has picked this up
    return response(kSetup, kOk);
  }
  wipe(form);
  std::string r = response(kSetup, kInvalid);
  for (portal::Key k : errors) addField(r, kBadField, byteValue(fieldOf(k)));
  if (!haveWhere) addField(r, kBadField, byteValue(kIndoor));
  return r;
}

std::string Conversation::status() const {
  std::string r = response(kStatus, kOk);
  addField(r, kPhase, byteValue(static_cast<uint8_t>(phase_)));
  if (phase_ == Phase::kFailed) addField(r, kFailure, byteValue(static_cast<uint8_t>(failure_)));
  return r;
}

bool Conversation::takeRescan() {
  bool r = rescan_;
  rescan_ = false;
  return r;
}

bool Conversation::takeSetup(portal::Form& out) {
  if (!submitted_) return false;
  submitted_ = false;
  out = form_;  // a copy, not a move: a moved-from short string can keep its text
  wipe(form_);
  return true;
}

void Conversation::setNetworks(const std::vector<portal::Network>& nets, bool scanning) {
  if (rescan_) return;  // the request hasn't been picked up yet
  nets_.assign(nets.begin(), nets.begin() + std::min(nets.size(), kMaxNetworks));
  scanning_ = scanning;
}

void Conversation::setPhase(Phase p, Failure f) {
  if (submitted_) return;  // about the time before the form the app just sent
  phase_ = p;
  failure_ = f;
}

void Conversation::forget() {
  wipe(form_);
  submitted_ = rescan_ = scanning_ = false;
  nets_.clear();
  phase_ = Phase::kIdle;
}

bool bluetoothWanted(bool setupWifiOn, int phonesOnWifi, uint32_t msSincePhones, bool appConnected) {
  if (!setupWifiOn) return false;
  return appConnected || (phonesOnWifi == 0 && msSincePhones >= kAfterPhonesMs);
}

void Guard::connected(uint32_t now) {
  connected_ = true;
  proved_ = false;
  wrong_ = 0;
  since_ = now;
}

void Guard::disconnected(uint32_t now) {
  if (connected_ && !proved_ && ++failedInARow_ >= kMaxFailedInARow) {
    failedInARow_ = 0;
    resting_ = true;
    restSince_ = now;
  }
  connected_ = proved_ = false;
}

void Guard::wrongPassword() { wrong_++; }

void Guard::proved(uint32_t now) {
  if (!connected_) return;
  proved_ = true;
  failedInARow_ = 0;
  since_ = now;
}

void Guard::request(uint32_t now) {
  if (proved_) since_ = now;
}

void Guard::stopped() { connected_ = proved_ = false; }

// The events come from another task, so `since_` can be slightly newer than `now`.
static uint32_t elapsed(uint32_t now, uint32_t since) {
  int32_t d = static_cast<int32_t>(now - since);
  return d > 0 ? static_cast<uint32_t>(d) : 0;
}

bool Guard::shouldDrop(uint32_t now) const {
  if (!connected_) return false;
  if (proved_) return elapsed(now, since_) >= kIdleMs;
  return wrong_ >= kMaxWrong || elapsed(now, since_) >= kProveMs;
}

bool Guard::resting(uint32_t now) {
  if (resting_ && elapsed(now, restSince_) >= kRestMs) resting_ = false;
  return resting_;
}

}  // namespace appsetup
}  // namespace core
