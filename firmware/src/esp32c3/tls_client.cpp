#include "tls_client.h"

#include <time.h>

#include "../log.h"
#include "../pinned_roots.h"
#include "board.h"
#include "esp32_compat.h"

PinnedClient::PinnedClient() {
  setCACert(kPinnedRoots);
  setHandshakeTimeout(15);  // seconds
}

static core::esp32::CertTime fromCert(const mbedtls_x509_time& t) {
  return {t.year, t.mon, t.day, t.hour, t.min, t.sec};
}

int PinnedClient::connect(const char* host, uint16_t port, int32_t timeoutMs) {
  datesFailed_ = false;
  int r = NetworkClientSecure::connect(host, port, timeoutMs);  // checks the chain and the server name
  if (r <= 0) return r;
  // This core's TLS library ignores certificate dates (MBEDTLS_HAVE_TIME_DATE is off), so check every certificate the
  // server sent. The caller only connects once NTP has set the clock.
  time_t t = time(nullptr);
  struct tm u;
  gmtime_r(&t, &u);
  core::esp32::CertTime now{u.tm_year + 1900, u.tm_mon + 1, u.tm_mday, u.tm_hour, u.tm_min, u.tm_sec};
  const mbedtls_x509_crt* c = getPeerCertificate();
  bool ok = c != nullptr;
  for (; c && ok; c = c->next) ok = core::esp32::certDatesValid(fromCert(c->valid_from), fromCert(c->valid_to), now);
  if (ok) return r;
  datesFailed_ = true;
  LOGLN("[tls] refused: certificate expired or not valid yet");
  stop();
  return 0;
}

size_t PinnedClient::readSome(uint8_t* buf, size_t max, uint32_t stallMs) {
  uint32_t start = millis();
  for (;;) {
    int have = available();
    if (have > 0) {
      int n = read(buf, static_cast<size_t>(have) < max ? have : max);
      return n > 0 ? n : 0;
    }
    if (!connected() || millis() - start >= stallMs) return 0;
    boardFeedWatchdog();
    delay(5);
  }
}

String PinnedClient::readBody(int size, size_t max) {
  static const uint32_t kBodyMs = 15000;
  String body;
  size_t want = size >= 0 && static_cast<size_t>(size) < max ? size : max;
  uint32_t start = millis();
  uint8_t buf[256];
  while (body.length() < want) {
    uint32_t used = millis() - start;
    if (used >= kBodyMs) break;
    size_t left = want - body.length();
    size_t n = readSome(buf, left < sizeof buf ? left : sizeof buf, kBodyMs - used);
    if (n == 0) break;
    body.concat(reinterpret_cast<const char*>(buf), n);
    if (size < 0 && body.endsWith("0\r\n\r\n")) break;  // end of a chunked body (callers only search inside it)
  }
  return body;
}
