// Signed HTTPS uploads on the ESP32-C3. Same requests and answers as src/uploader.cpp (ESP8266); only the TLS client
// differs.
#include "uploader.h"

#include <Arduino.h>
#include <HTTPClient.h>
#include <time.h>

#include "config.h"
#include "sha256.h"
#include "tls_client.h"

void uploaderBegin() {}  // PinnedClient reads the pinned roots from flash for each connection

static uint32_t parseRetryAfter(const String& body) {
  int i = body.indexOf("\"retry_after_s\":");
  return i < 0 ? 0 : static_cast<uint32_t>(body.substring(i + 16).toInt());
}

UploadResult uploadNow(const std::string& deviceId, const std::string& secretHex, bool sendEnrollSecret,
                       const std::string& body) {
  UploadResult r{core::UploadOutcome::kNetworkError, -1, 0, 0, ESP.getFreeHeap(), ESP.getFreeHeap(), 0, -1};
  uint32_t t0 = millis();
  char ts[16];
  snprintf(ts, sizeof ts, "%lu", static_cast<unsigned long>(time(nullptr)));
  std::string sig = core::signUpload(secretHex, ts, body);

  PinnedClient client;
  HTTPClient http;
  http.setConnectTimeout(15000);
  http.setTimeout(15000);  // >= 15 s: function cold starts
  http.setReuse(false);
  if (!http.begin(client, INGEST_HOST, 443, INGEST_PATH, true)) {
    r.ms = millis() - t0;
    return r;
  }
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Id", deviceId.c_str());
  http.addHeader("X-Timestamp", ts);
  http.addHeader("X-Signature", sig.c_str());
  if (sendEnrollSecret) http.addHeader("X-Enroll-Secret", secretHex.c_str());
  int code = http.POST(reinterpret_cast<uint8_t*>(const_cast<char*>(body.data())), body.size());
  r.heapMin = ESP.getFreeHeap();
  String resp = code > 0 ? client.readBody(http.getSize(), 2048) : String();
  if (code <= 0) {
    char err[8];
    r.sslError = client.datesFailed() ? 1 : client.lastError(err, sizeof err);  // 1 = certificate dates, <0 = mbedTLS
  }
  http.end();
  r.httpCode = code;
  r.ms = millis() - t0;
  if (code <= 0) {
    r.outcome = core::UploadOutcome::kNetworkError;
  } else if (code >= 200 && code < 300) {
    r.outcome = core::UploadOutcome::kOk;
    int i = resp.indexOf("\"accepted\":");
    if (i >= 0) r.accepted = resp.substring(i + 11).toInt();
  } else if (code == 401 && resp.indexOf("clock_skew") >= 0) {
    r.outcome = core::UploadOutcome::kClockSkew;
  } else if (code == 403) {
    r.outcome = core::UploadOutcome::kNotRegistered;
  } else if (code == 429) {
    r.outcome = core::UploadOutcome::kRateLimited;
    r.retryAfterS = parseRetryAfter(resp);
  } else if (code == 400 || code == 401 || code == 413) {
    r.outcome = core::UploadOutcome::kRejected;
  } else {
    r.outcome = core::UploadOutcome::kNetworkError;  // 5xx etc.
  }
  return r;
}
