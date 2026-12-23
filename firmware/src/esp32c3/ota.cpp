// Updates over WiFi on the custom sensor board (ESP32-C3). Founder decision 2026-12-23: signed with the same founder key
// as the ESP8266 builds, checked twice, and undone if the new version can't upload. Rules: core/ota_policy.h (stages,
// timing) and core/ota_slots.h (signed image format, trial of a new version).
// NOT TESTED ON HARDWARE: no board exists yet.
#include "ota.h"

#include <Arduino.h>
#include <HTTPClient.h>
#include <Update.h>
#include <esp_ota_ops.h>
#include <mbedtls/pk.h>
#include <string.h>
#include <time.h>

#include "board.h"
#include "config.h"
#include "improv_serial.h"
#include "kvstore.h"
#include "log.h"
#include "ota_slots.h"
#include "setup_portal.h"
#include "storage_fs.h"
#include "tls_client.h"

#ifndef UPDATE_SIGN
#error "UPDATE_SIGN must be defined (platformio.ini): without it the core accepts unsigned updates"
#endif
static_assert(UPDATE_ERROR_SIZE == 5 && UPDATE_ERROR_MAGIC_BYTE == 8 && UPDATE_ERROR_SIGN == 14,
              "update core::slotFailureCode");
static_assert(core::kSlotSize == core::kOtaMaxImage, "slot size and manifest limit must match");

// Public keys (PEM, in flash), as in src/ota.cpp: the dev key exists only in dev builds, the release key only after the
// founder creates it (tools/ota_keys.py release). Missing key = OTA off.
__attribute__((weak)) const char* otaDevPublicKeyPem() { return nullptr; }
__attribute__((weak)) const char* otaReleasePublicKeyPem() { return nullptr; }

// The core would otherwise mark a new version as good at boot, before it has proved anything. Must be extern "C": the
// weak default is in a C file (esp32-hal-misc.c), and a C++ name would silently not replace it.
extern "C" bool verifyRollbackLater() { return true; }

static const char* kTrialPath = "/ota";
static const uint32_t kDownloadMaxMs = 10UL * 60 * 1000;
static const uint32_t kStallMs = 15000;  // give up when no data arrives for this long
static const char* gPem = nullptr;
static std::string gDeviceId;
static bool gScheduled = false;
static uint32_t gNextCheck = 0;
static core::OtaFailures gFailures;
static core::TrialLog gTrials;
static bool gOnTrial = false;

// Is this the public half of an RSA-2048 key? Leaves the key in `pk` (the caller frees it either way).
static bool loadKey(const char* pem, mbedtls_pk_context& pk) {
  mbedtls_pk_init(&pk);
  return mbedtls_pk_parse_public_key(&pk, reinterpret_cast<const uint8_t*>(pem), strlen(pem) + 1) == 0 &&
         mbedtls_pk_get_type(&pk) == MBEDTLS_PK_RSA && mbedtls_pk_get_bitlen(&pk) == 2048;
}

// Our own signature check (RSA-PSS, SHA-256, longest salt), independent of the core's updater.
static bool signatureOk(core::SignedImage& img) {
  if (!img.complete()) return false;
  uint8_t hash[32];
  img.finish(hash);
  mbedtls_pk_context pk;
  mbedtls_pk_rsassa_pss_options opt = {.mgf1_hash_id = MBEDTLS_MD_SHA256, .expected_salt_len = 256 - 32 - 2};
  bool ok = loadKey(gPem, pk) && mbedtls_pk_verify_ext(MBEDTLS_PK_RSASSA_PSS, &opt, &pk, MBEDTLS_MD_SHA256, hash,
                                                       sizeof hash, img.signature(), 256) == 0;
  mbedtls_pk_free(&pk);
  return ok;
}

void otaBegin(const std::string& deviceId) {
  gDeviceId = deviceId;
  esp_ota_img_states_t st;
  gOnTrial = esp_ota_get_state_partition(esp_ota_get_running_partition(), &st) == ESP_OK &&
             st == ESP_OTA_IMG_PENDING_VERIFY;
  if (gOnTrial) LOGLN("[ota] this version is on trial until its first successful upload");
  core::KvRecord rec;
  uint16_t schema = 0;
  core::LoadResult lr = core::loadRecord(fileStore(), kTrialPath, rec, schema);
  if (lr == core::LoadResult::kOk || lr == core::LoadResult::kRecoveredFromTmp) gTrials.fromRecord(rec);

  const char* which = "dev";
  const char* pem = otaDevPublicKeyPem();
  if (!pem) {
    pem = otaReleasePublicKeyPem();
    which = "release";
  }
  if (!pem) {
    LOGLN("[ota] off (no signing key in this build)");
    return;
  }
  mbedtls_pk_context pk;
  bool ok = loadKey(pem, pk);
  mbedtls_pk_free(&pk);
  if (!ok) {
    LOGLN("[ota] off (bad signing key)");
    return;
  }
  gPem = pem;
  LOGF("[ota] on key=%s\n", which);
}

void otaUploadSucceeded() {
  if (!gOnTrial) return;
  gOnTrial = false;
  esp_err_t e = esp_ota_mark_app_valid_cancel_rollback();
  LOGF("[ota] new version works: kept (err=%d)\n", (int)e);
}

static bool startGet(HTTPClient& http, PinnedClient& client, const char* path) {
  http.setConnectTimeout(15000);
  http.setTimeout(15000);
  http.setReuse(false);
  return http.begin(client, INGEST_HOST, 443, path, true);
}

static bool fetchManifest(core::OtaManifest& m) {
  PinnedClient client;
  HTTPClient http;
  if (!startGet(http, client, core::kSlotManifestPath)) return false;
  int code = http.GET();
  int len = http.getSize();
  String body = code == 200 && len > 0 && len <= 4096 ? client.readBody(len, 4096) : String();
  http.end();
  if (code == 404) {
    LOGLN("[ota] no update published");
    return false;
  }
  if (code != 200 || static_cast<int>(body.length()) != len) {
    LOGF("[ota] manifest http=%d len=%d heap=%lu\n", code, len, (unsigned long)ESP.getFreeHeap());
    return false;
  }
  if (!core::parseOtaManifest(body.c_str(), m) || !core::slotImageOk(m)) {
    LOGLN("[ota] manifest invalid");
    return false;
  }
  return true;
}

// Count the trial before the new version can start: if it never works, the old one must know not to repeat it forever.
static bool recordTrial(const std::string& image) {
  gTrials.started(image, static_cast<uint32_t>(time(nullptr)));
  return core::saveRecord(fileStore(), kTrialPath, gTrials.toRecord(), 1);
}

// Downloads into the unused slot. True only if both signature checks passed and the new version is set to start next.
static bool install(const core::OtaManifest& m, const std::string& image, int& error) {
  error = 0;
  PinnedClient client;
  HTTPClient http;
  if (!startGet(http, client, m.path.c_str())) return false;
  int code = http.GET();
  if (code != 200 || http.getSize() != static_cast<int>(m.size)) {
    LOGF("[ota] download http=%d len=%d expected=%lu\n", code, http.getSize(), (unsigned long)m.size);
    http.end();
    return false;
  }
  UpdaterRSAVerifier verifier(reinterpret_cast<const uint8_t*>(gPem), strlen(gPem) + 1, HASH_SHA256);
  // Static, because the updater keeps a pointer to the installed checker and there is no way to take it out again.
  // (Its key is parsed again for each update, above; this object only forwards to it while install() runs.)
  struct Forward : UpdaterVerifyClass {
    UpdaterVerifyClass* to = nullptr;
    bool verify(SHA2Builder* h, const void* sig, size_t n) override { return to && to->verify(h, sig, n); }
    int getHashType() const override { return HASH_SHA256; }
  };
  static Forward forward;
  forward.to = &verifier;
  bool ok = false;
  if (Update.installSignature(&forward) && Update.begin(m.size)) {
    core::SignedImage img(m.size);
    static uint8_t buf[1024];
    uint32_t start = millis();
    size_t got = 0;
    while (got < m.size && millis() - start < kDownloadMaxMs) {
      size_t want = m.size - got < sizeof buf ? m.size - got : sizeof buf;
      size_t n = client.readSome(buf, want, kStallMs);
      if (n == 0) break;
      img.feed(buf, n);
      if (Update.write(buf, n) != n) break;
      got += n;
      boardFeedWatchdog();
      delay(1);
    }
    if (got != m.size) {
      error = Update.getError();
      Update.abort();
    } else if (!signatureOk(img)) {  // our check comes first: only end() below makes the new version bootable
      error = UPDATE_ERROR_SIGN;
      Update.abort();
    } else if (!recordTrial(image)) {
      LOGLN("[ota] can't save the trial record: not installing");
      Update.abort();
    } else {
      ok = Update.end();
      if (!ok) error = Update.getError();
    }
  } else {
    error = Update.getError();
  }
  forward.to = nullptr;
  http.end();
  return ok;
}

static void check(const std::string& currentVersion) {
  core::OtaManifest m;
  if (!fetchManifest(m)) return;
  std::string image = m.path + ":" + std::to_string(m.size);
  uint32_t now = static_cast<uint32_t>(time(nullptr));  // valid: the caller only checks for updates once NTP has run
  if (!core::otaEligible(m, gDeviceId, currentVersion) || gFailures.blocks(image) ||
      gTrials.blocks(image, now)) {
    LOGF("[ota] nothing to install (have %s, published %s stage=%s%s)\n", currentVersion.c_str(), m.version.c_str(),
         m.stage.c_str(), gTrials.blocks(image, now) ? ", didn't work here before" : "");
    return;
  }
  LOGF("[ota] updating %s -> %s heap=%lu\n", currentVersion.c_str(), m.version.c_str(),
       (unsigned long)ESP.getFreeHeap());
  int error = 0;
  boardFeedWatchdog();
  if (!install(m, image, error)) {
    gFailures.record(image, core::slotFailureCode(error));
    // UPDATE_ERROR_SIGN (14) = the image wasn't signed with our key: it is never booted.
    LOGF("[ota] failed update_err=%d; still on %s\n", error, currentVersion.c_str());
    return;
  }
  LOGF("[ota] installed %s (signature ok); restarting\n", m.version.c_str());
  Serial.flush();
  delay(200);
  ESP.restart();
}

static void goBack() {
  LOGLN("[ota] no successful upload on the new version: going back to the old one");
  Serial.flush();
  delay(200);
  esp_err_t e = esp_ota_mark_app_invalid_rollback_and_reboot();  // restarts; returns only if there is no old version
  gOnTrial = false;
  LOGF("[ota] can't go back (err=%d); keeping this version\n", (int)e);
}

void otaPoll(uint32_t nowMs, bool canRun, const std::string& currentVersion) {
  if (gOnTrial) {  // finish the trial before looking for anything newer
    // Not in the middle of someone's setup, but not for ever either: a broken version may keep a phone on that page.
    bool busy = improvBusy() || portalPhoneBusy();
    if (core::trialExpired(nowMs) && (!busy || nowMs >= 2 * core::kTrialMs)) goBack();
    return;
  }
  if (!gPem || !canRun) return;
  if (!gScheduled) {  // first time RUNNING since boot: check a couple of minutes from now
    gScheduled = true;
    gNextCheck = nowMs + core::kOtaFirstCheckMs;
  }
  if (static_cast<int32_t>(nowMs - gNextCheck) < 0) return;
  gNextCheck = nowMs + core::kOtaIntervalMs + core::otaJitterMs(gDeviceId);
  check(currentVersion);
}
