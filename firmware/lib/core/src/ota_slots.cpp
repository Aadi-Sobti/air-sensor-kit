#include "ota_slots.h"

#include <cstring>

namespace core {

bool slotImageOk(const OtaManifest& m) {
  return m.path.compare(0, std::strlen(kSlotImagePrefix), kSlotImagePrefix) == 0 && m.size > kSlotSignatureBlock &&
         m.size <= kSlotSize;
}

void SignedImage::feed(const uint8_t* data, size_t n) {
  size_t body = total_ > kSlotSignatureBlock ? total_ - kSlotSignatureBlock : 0;
  if (pos_ < body) {
    size_t take = n < body - pos_ ? n : body - pos_;
    sha_.update(data, take);
    pos_ += take;
    data += take;
    n -= take;
  }
  if (n && pos_ >= body) {
    size_t at = pos_ - body;
    if (at + n <= kSlotSignatureBlock) std::memcpy(sig_ + at, data, n);
    pos_ += n;  // too much data: pos_ != total_, so complete() stays false
  }
}

int slotFailureCode(int e) {
  // 5 SIZE, 8 MAGIC_BYTE, 14 SIGN: this image can never work. 3 READ, after our signature check passed, would mean
  // the image isn't bootable here, but it can also be a flash hiccup: retry.
  return e == 5 || e == 8 || e == 14 ? 12 : 0;
}

void TrialLog::started(const std::string& img, uint32_t nowS) {
  if (img != image) {
    image = img;
    tries = 0;
  }
  tries++;
  last = nowS;
}

KvRecord TrialLog::toRecord() const {
  KvRecord r;
  r.set("image", image);
  r.setInt("tries", tries);
  r.setInt("last", static_cast<long>(last));
  return r;
}

void TrialLog::fromRecord(const KvRecord& r) {
  image = r.get("image");
  tries = static_cast<int>(r.getInt("tries", 0));
  last = static_cast<uint32_t>(r.getInt("last", 0));
}

}  // namespace core
