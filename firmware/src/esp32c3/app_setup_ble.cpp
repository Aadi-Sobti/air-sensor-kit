// The radio side of setup from the phone app: Espressif's "protocomm" with its Security 2 (SRP6a + AES-256-GCM), which is
// part of the ESP32 core. Both sides prove they know the setup password from the sticker without sending it, and
// everything after that is encrypted. The password can't be worked out from what goes over the air, not even by someone
// who records or relays it. Needs ESP-IDF 5.5.5 or newer: older ones accept a crafted key without the password.
//
// Three tasks meet here: the main loop, the Bluetooth task (handleMessage) and the system event task (onEvent). gLock
// covers everything they share. It is never held while starting or stopping Bluetooth, which wait for those tasks.
#include "app_setup_ble.h"

#include <Arduino.h>
#include <esp_event.h>
#include <esp_idf_version.h>
#include <esp_random.h>
#include <mbedtls/bignum.h>
#include <mbedtls/dhm.h>
#include <mbedtls/sha512.h>

#include <mutex>

#include "app_setup.h"
#include "config.h"
#include "log.h"
#include "setup_portal.h"

extern "C" {
#include <host/ble_gap.h>
#include <protocomm.h>
#include <protocomm_ble.h>
#include <protocomm_security2.h>
// Tells the core to keep the Bluetooth memory (it gives it away at start if nothing says this).
bool bleInUse(void) { return true; }
}

static_assert(ESP_IDF_VERSION >= ESP_IDF_VERSION_VAL(5, 5, 5), "older ESP-IDF: setup password check can be bypassed");

namespace as = core::appsetup;

static const char kUser[] = "prosefire";  // the protocol wants a user name; it is the same for every sensor
static const char kSessionEndpoint[] = "prov-session", kSetupEndpoint[] = "setup";
static const size_t kSaltLen = 16;
// Service 9b260f47-35fc-4231-a38c-8b9c022dd86d, last byte first. The two characteristics are the same with ff51 / ff52
// in place of 0f47. The app knows these.
static const uint8_t kService[16] = {0x6d, 0xd8, 0x2d, 0x02, 0x9c, 0x8b, 0x8c, 0xa3,
                                     0x31, 0x42, 0xfc, 0x35, 0x47, 0x0f, 0x26, 0x9b};
// Below this much free memory Bluetooth stays off and the setup page has the sensor to itself. Provisional: measure on
// the first board.
static const uint32_t kMinHeap = 90 * 1024;
static const uint32_t kRetryMs = 60000;  // after a failed start

static const Identity* gId = nullptr;
static std::mutex gLock;
static as::Conversation gTalk;
static as::Guard gGuard;
static uint16_t gConn = 0;

static protocomm_t* gPc = nullptr;  // main loop only, like everything below
static uint8_t gSalt[kSaltLen], gVerifier[384];
static size_t gVerifierLen = 0;  // 0 = not made yet
static uint32_t gPhonesAt = 0, gRetryAt = 0, gDropAt = 0;
static bool gPhonesSeen = false, gRetryLater = false, gTaken = false;

static esp_err_t handleMessage(uint32_t, const uint8_t* in, ssize_t n, uint8_t** out, ssize_t* outLen, void*) {
  std::string r;
  {
    std::lock_guard<std::mutex> l(gLock);
    gGuard.request(millis());
    r = gTalk.handle(in, n > 0 ? static_cast<size_t>(n) : 0);
  }
  // `in` is protocomm's own decrypted copy, which it frees without clearing. It can hold the WiFi password and address.
  volatile uint8_t* clear = const_cast<uint8_t*>(in);
  for (ssize_t i = 0; i < n; i++) clear[i] = 0;
  *out = static_cast<uint8_t*>(malloc(r.size()));
  if (!*out) return ESP_ERR_NO_MEM;
  memcpy(*out, r.data(), r.size());
  *outLen = static_cast<ssize_t>(r.size());
  return ESP_OK;
}

static void onEvent(void*, esp_event_base_t base, int32_t id, void* data) {
  std::lock_guard<std::mutex> l(gLock);
  uint32_t now = millis();
  if (base == PROTOCOMM_TRANSPORT_BLE_EVENT) {
    if (id == PROTOCOMM_TRANSPORT_BLE_CONNECTED) {
      gConn = static_cast<const protocomm_ble_event_t*>(data)->conn_handle;
      gGuard.connected(now);
    } else if (id == PROTOCOMM_TRANSPORT_BLE_DISCONNECTED) {
      gGuard.disconnected(now);
    }
  } else if (base == PROTOCOMM_SECURITY_SESSION_EVENT) {
    if (id == PROTOCOMM_SECURITY_SESSION_SETUP_OK) {
      gGuard.proved(now);
    } else {
      gGuard.wrongPassword();
    }
  }
}

// What the sensor checks the setup password against: verifier = 5 ^ SHA512(salt | SHA512(user ":" password)) mod the
// 3072-bit prime of RFC 3526, which is the one SRP uses (RFC 5054). Espressif's esp_srp_gen_salt_verifier() does the same
// but gets it wrong for 1 salt in 256 (one that starts with a zero byte), and then refuses the right password.
static bool makeVerifier(const std::string& password) {
  static const uint8_t prime[] = MBEDTLS_DHM_RFC3526_MODP_3072_P_BIN;
  static_assert(sizeof prime == sizeof gVerifier, "3072 bits");
  esp_fill_random(gSalt, sizeof gSalt);
  gSalt[0] |= 0x80;  // never a leading zero byte, which some client software drops
  uint8_t hash[64];
  mbedtls_sha512_context sha;
  mbedtls_sha512_init(&sha);
  bool ok = mbedtls_sha512_starts(&sha, 0) == 0 &&
            mbedtls_sha512_update(&sha, reinterpret_cast<const uint8_t*>(kUser), sizeof kUser - 1) == 0 &&
            mbedtls_sha512_update(&sha, reinterpret_cast<const uint8_t*>(":"), 1) == 0 &&
            mbedtls_sha512_update(&sha, reinterpret_cast<const uint8_t*>(password.data()), password.size()) == 0 &&
            mbedtls_sha512_finish(&sha, hash) == 0 && mbedtls_sha512_starts(&sha, 0) == 0 &&
            mbedtls_sha512_update(&sha, gSalt, sizeof gSalt) == 0 &&
            mbedtls_sha512_update(&sha, hash, sizeof hash) == 0 && mbedtls_sha512_finish(&sha, hash) == 0;
  mbedtls_sha512_free(&sha);
  mbedtls_mpi n, g, x, v;
  mbedtls_mpi_init(&n);
  mbedtls_mpi_init(&g);
  mbedtls_mpi_init(&x);
  mbedtls_mpi_init(&v);
  ok = ok && mbedtls_mpi_read_binary(&n, prime, sizeof prime) == 0 && mbedtls_mpi_lset(&g, 5) == 0 &&
       mbedtls_mpi_read_binary(&x, hash, sizeof hash) == 0 && mbedtls_mpi_exp_mod(&v, &g, &x, &n, nullptr) == 0;
  size_t len = ok ? mbedtls_mpi_size(&v) : 0;
  if (len == 0 || mbedtls_mpi_write_binary(&v, gVerifier, len) != 0) len = 0;
  mbedtls_mpi_free(&n);
  mbedtls_mpi_free(&g);
  mbedtls_mpi_free(&x);  // clears it too
  mbedtls_mpi_free(&v);
  memset(hash, 0, sizeof hash);
  gVerifierLen = len;
  return len > 0;
}

void appSetupBegin(const Identity* id) {
  gId = id;
  gTalk.begin(FW_VERSION, id->deviceId);
  esp_event_handler_register(PROTOCOMM_TRANSPORT_BLE_EVENT, ESP_EVENT_ANY_ID, onEvent, nullptr);
  esp_event_handler_register(PROTOCOMM_SECURITY_SESSION_EVENT, ESP_EVENT_ANY_ID, onEvent, nullptr);
}

static bool startBluetooth() {
  uint32_t heap = ESP.getFreeHeap(), t0 = millis();
  if (heap < kMinHeap) {
    LOGF("[ble] not started: heap=%lu\n", (unsigned long)heap);
    return false;
  }
  // Once per start, with the setup WiFi already on: the chip's random numbers are only truly random while its radio runs.
  if (gVerifierLen == 0 && !makeVerifier(gId->setupPassword)) {
    LOGLN("[ble] not started: no verifier");
    return false;
  }
  static protocomm_security2_params_t params;  // protocomm keeps pointers to the salt and verifier
  params.salt = reinterpret_cast<const char*>(gSalt);
  params.salt_len = kSaltLen;
  params.verifier = reinterpret_cast<const char*>(gVerifier);
  params.verifier_len = static_cast<uint16_t>(gVerifierLen);

  static protocomm_ble_name_uuid_t endpoints[] = {{kSessionEndpoint, 0xFF51}, {kSetupEndpoint, 0xFF52}};
  protocomm_ble_config_t cfg = {};
  strlcpy(cfg.device_name, portalApSsid().c_str(), sizeof cfg.device_name);  // same name as the setup WiFi
  memcpy(cfg.service_uuid, kService, sizeof kService);
  cfg.nu_lookup = endpoints;
  cfg.nu_lookup_count = 2;

  gPc = protocomm_new();
  // Security and the handler go in before the radio starts, so there is no moment without them.
  esp_err_t e = gPc ? protocomm_set_security(gPc, kSessionEndpoint, &protocomm_security2, &params) : ESP_ERR_NO_MEM;
  if (e == ESP_OK) e = protocomm_add_endpoint(gPc, kSetupEndpoint, handleMessage, nullptr);
  if (e == ESP_OK) e = protocomm_ble_start(gPc, &cfg);
  if (e != ESP_OK) {
    LOGF("[ble] not started: err=%d\n", (int)e);
    protocomm_delete(gPc);  // accepts nullptr
    gPc = nullptr;
    return false;
  }
  LOGF("[ble] on ms=%lu heap=%lu->%lu\n", (unsigned long)(millis() - t0), (unsigned long)heap,
       (unsigned long)ESP.getFreeHeap());
  return true;
}

static void stopBluetooth(uint32_t nowMs) {
  esp_err_t e = protocomm_ble_stop(gPc);  // also ends a connection
  if (e != ESP_OK) {  // still running: keep it, and try again on the next pass
    static uint32_t lastLog = 0;
    if (nowMs - lastLog >= 10000) LOGF("[ble] stop err=%d\n", (int)e);
    if (nowMs - lastLog >= 10000) lastLog = nowMs;
    return;
  }
  protocomm_delete(gPc);
  gPc = nullptr;
  gTaken = false;
  std::lock_guard<std::mutex> l(gLock);
  gGuard.stopped();
  gTalk.forget();
  LOGF("[ble] off heap=%lu\n", (unsigned long)ESP.getFreeHeap());
}

// What the app is told: its own attempt, or that someone is setting the sensor up another way.
static void reportPhase() {
  int failure = 0;
  PortalApp mine = portalAppResult(failure);
  if (mine == PortalApp::kTesting) {
    gTalk.setPhase(as::Phase::kTesting);
  } else if (mine == PortalApp::kSuccess) {
    gTalk.setPhase(as::Phase::kSuccess);
  } else if (portalOthersTesting()) {
    gTalk.setPhase(as::Phase::kPageBusy);
  } else if (portalOthersDone()) {
    gTalk.setPhase(as::Phase::kPageDone);
  } else if (gTaken) {
    gTalk.setPhase(as::Phase::kFailed, as::Failure::kTaken);
  } else if (mine == PortalApp::kFailed) {
    gTalk.setPhase(as::Phase::kFailed, static_cast<as::Failure>(failure));
  } else {
    gTalk.setPhase(as::Phase::kIdle);
  }
}

void appSetupPoll(uint32_t nowMs) {
  if (!gId) return;
  int phones = portalPhones();
  if (phones > 0) {
    gPhonesSeen = true;
    gPhonesAt = nowMs;
  }
  bool proved, drop, resting;
  uint16_t conn;
  {
    std::lock_guard<std::mutex> l(gLock);
    proved = gGuard.isProved();
    drop = gGuard.shouldDrop(nowMs);
    resting = gGuard.resting(nowMs);
    conn = gConn;
  }
  bool want = !resting && as::bluetoothWanted(portalActive(), phones, gPhonesSeen ? nowMs - gPhonesAt : UINT32_MAX, proved);
  if (!want) {
    portalAppPresent(false);
    if (gPc) stopBluetooth(nowMs);
    return;
  }
  if (!gPc) {
    if (gRetryLater && static_cast<int32_t>(nowMs - gRetryAt) < 0) return;
    gRetryLater = !startBluetooth();
    gRetryAt = millis() + kRetryMs;
    return;
  }
  portalAppPresent(proved);
  if (drop && nowMs - gDropAt >= 1000) {
    gDropAt = nowMs;
    LOGLN("[ble] connection dropped (no or wrong setup password, or silent)");
    ble_gap_terminate(conn, BLE_ERR_REM_USER_CONN_TERM);
  }

  bool rescan, submitted;
  core::portal::Form form;
  {
    std::lock_guard<std::mutex> l(gLock);
    rescan = gTalk.takeRescan();
    submitted = gTalk.takeSetup(form);
  }
  if (rescan) portalRescan();
  if (submitted) {
    gTaken = !portalSubmitFromApp(form);
    as::wipe(form);
  }
  bool scanning = false;
  const std::vector<core::portal::Network>& nets = portalNetworks(scanning);
  std::lock_guard<std::mutex> l(gLock);
  gTalk.setNetworks(nets, scanning);
  reportPhase();
}
