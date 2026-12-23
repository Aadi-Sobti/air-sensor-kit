#include "setup_portal.h"
#include "log.h"

#include <Arduino.h>
#include <DNSServer.h>
#if !defined(ESP32)
#include <ESP8266WebServer.h>  // also in platform_web.h; here it keeps the v1 image's link order (byte-for-byte same)
#endif

#include <algorithm>
#include <map>
#include <string>
#include <vector>

#include "config.h"
#include "net.h"
#include "platform.h"
#include "platform_web.h"
#if defined(ESP32)
#include "app_setup.h"
#endif

namespace pt = core::portal;

static const IPAddress kApIp(192, 168, 4, 1);
static const uint32_t kHoldAfterSuccessMs = 60000;  // keep the AP so the phone sees "You're all set!"

// Created only while the AP is up (they cost ~6 KB of RAM, which TLS uploads need the rest of the time).
static DNSServer* gDnsP = nullptr;
static SetupWebServer* gServerP = nullptr;
#define gDns (*gDnsP)
#define gServer (*gServerP)
static const Identity* gId = nullptr;
static PortalSavedFn gOnSaved = nullptr;
static std::string gSsid;
static bool gActive = false, gClientSeen = false;
static std::vector<pt::Network> gNets;

enum class Phase { kIdle, kTesting, kSuccess, kFailed };
static Phase gPhase = Phase::kIdle;
static uint32_t gTestStartAt = 0;
static bool gTestPending = false;  // start the test ~0.5 s after replying, so the page gets out first
static pt::Form gForm;  // password only kept while the test runs
static pt::Key gFailKey = pt::kErrPassword;
static uint32_t gHoldUntil = 0;
static bool gHolding = false;
static std::string gSavedSsid;     // the saved home network (if any): the setup WiFi opens on its channel
static int gApChannel = 1;
static bool gChannelPicked = false;
static int gStations = 0;
static uint32_t gLastActivity = 0;  // last phone join or page request
#if defined(ESP32)
static PortalApp gApp = PortalApp::kNone;  // the phone app's attempt (Bluetooth), if there is one
static int gAppFailure = 0;
static bool gAppPresent = false;
#endif

// Dev builds log each page request's host + path (src/dev/dev_log.cpp), to see what a phone asks for when the
// captive page doesn't pop up. Release builds: no-op.
__attribute__((weak)) void devLogPortalRequest(SetupWebServer&) {}

static void noteRequest() {
  gLastActivity = millis();
  devLogPortalRequest(gServer);
}

static pt::Lang lang() { return pt::pickLang(gServer.header("Accept-Language").c_str()); }

// Running out of memory while building a page crashes the sensor (exceptions are off), which drops the setup WiFi
// and the phone with it (seen on hardware 2026-11-22). So check first: the page needs one free block of
// kPageReserve plus room for small temporary strings (the CSS copy is ~3.5 KB). If that isn't there, send a tiny page
// that reloads itself in 2 s; memory is usually back by then.
static constexpr uint32_t kPageTempRoom = 8 * 1024;
template <typename Build>
static void sendPage(Build build) {
  gServer.sendHeader("Cache-Control", "no-store");
  if (platformMaxFreeBlock() < pt::kPageReserve + 1024 || ESP.getFreeHeap() < pt::kPageReserve + kPageTempRoom) {
    LOGF("[portal] page deferred: low memory heap=%u maxblk=%u\n", (unsigned)ESP.getFreeHeap(),
         (unsigned)platformMaxFreeBlock());
    gServer.send_P(200, PSTR("text/html"),
                   PSTR("<!doctype html><meta http-equiv=\"refresh\" content=\"2\"><p>Loading&hellip; / Cargando&hellip;</p>"));
    return;
  }
  std::string html = build();
  platformSendPage(gServer, html);  // sent from the buffer, no copy
}

static void sendRedirect() {
  // Captive-portal trigger: OS connectivity probes and unknown hosts all land on the setup page.
  gServer.sendHeader("Location", "http://192.168.4.1/", true);
  gServer.sendHeader("Cache-Control", "no-store");
  gServer.send(302, "text/plain", "");
}

static void redirectToPortal() {
  noteRequest();
  sendRedirect();
}

static bool gScanning = false;

// Async scan, started right after the AP comes up (a blocking scan at boot would delay the first Improv answer,
// which must come within ~2 s). Results are collected in portalPoll.
static void startScan() {
#if defined(ESP32)
  netPrepareScan();
#endif
  WiFi.scanNetworks(true, false);
  gScanning = true;
}

static void collectScan() {
#if defined(ESP32)
  // The ESP32 refuses to scan while it is connecting to a network: try again every second, up to 10 times.
  static uint32_t lastTry = 0;
  static int tries = 0;
  int n = WiFi.scanComplete();
  if (n == WIFI_SCAN_RUNNING) return;
  if (n < 0 && tries < 10) {
    if (netTesting() || millis() - lastTry < 1000) return;
    lastTry = millis();
    tries++;
    startScan();
    return;
  }
  tries = 0;
#else
  int n = WiFi.scanComplete();
  if (n == WIFI_SCAN_RUNNING) return;
#endif
  gScanning = false;
  if (n < 0) return;
  gNets.clear();
  for (int i = 0; i < n; i++) {
    std::string s = WiFi.SSID(i).c_str();
    if (s.empty()) continue;
    auto it = std::find_if(gNets.begin(), gNets.end(), [&](const pt::Network& x) { return x.ssid == s; });
    if (it != gNets.end()) {
      it->rssi = std::max(it->rssi, (int)WiFi.RSSI(i));
      continue;
    }
    gNets.push_back({s, WiFi.RSSI(i), WiFi.encryptionType(i) != PLATFORM_WIFI_OPEN, WiFi.channel(i)});
  }
  WiFi.scanDelete();
  std::sort(gNets.begin(), gNets.end(), [](const pt::Network& a, const pt::Network& b) { return a.rssi > b.rssi; });
  // Move the setup WiFi to the home network's channel, once, and only before any phone has joined (moving it
  // later would drop the phone). Then testing the password doesn't switch channels.
  int ch = pt::pickApChannel(gNets, gSavedSsid);
  if (!gChannelPicked && WiFi.softAPgetStationNum() == 0 && !netTesting() && ch > 0 && ch != gApChannel) {
    gApChannel = ch;
    WiFi.softAP(gSsid.c_str(), gId ? gId->setupPassword.c_str() : nullptr, gApChannel);
    LOGF("[portal] ap channel=%d (matches nearby WiFi)\n", gApChannel);
  }
  gChannelPicked = true;
}

static void sendStatus();

// After the AP channel switch, phones reopen the captive browser at "/" (all probes redirect there), so "/"
// must show the current phase, exactly like /status.
static void handleRoot() {
  noteRequest();
  if (gPhase == Phase::kIdle) return sendPage([&] { return pt::formPage(lang(), gNets, gForm, {}); });
  sendStatus();
}

static void handleConnect() {
  noteRequest();
  if (gPhase == Phase::kTesting) return sendPage([&] { return pt::connectingPage(lang()); });
  std::map<std::string, std::string> f;
  for (int i = 0; i < gServer.args(); i++) f[gServer.argName(i).c_str()] = gServer.arg(i).c_str();
  pt::Form form;
  std::vector<pt::Key> errs = pt::validate(f, form);
  if (!errs.empty() || netTesting()) {
    if (errs.empty()) errs.push_back(pt::kErrNotFound);  // USB setup is testing right now; try again shortly
    form.password.clear();
    gForm = form;
    return sendPage([&] { return pt::formPage(lang(), gNets, form, errs); });
  }
  gForm = form;
  gPhase = Phase::kTesting;
#if defined(ESP32)
  gApp = PortalApp::kNone;
#endif
  LOGLN("[portal] testing new WiFi settings");  // never log SSID, password, or address
  sendPage([&] { return pt::connectingPage(lang()); });
  gTestPending = true;  // portalPoll starts the test; the AP then follows the router's channel (phones may rejoin)
  gTestStartAt = millis() + 500;
}

static void handleStatus() {
  noteRequest();
  sendStatus();
}

static void sendStatus() {
  switch (gPhase) {
    case Phase::kTesting: return sendPage([&] { return pt::connectingPage(lang()); });
    case Phase::kSuccess: return sendPage([&] { return pt::donePage(lang()); });
    case Phase::kFailed: return sendPage([&] { return pt::formPage(lang(), gNets, gForm, {gFailKey}); });
    default: return sendRedirect();
  }
}

static void registerRoutes();

static void startAp() {
  WiFi.softAPConfig(kApIp, kApIp, IPAddress(255, 255, 255, 0));
  netSetApActive(true);
  // WPA2 with the per-device setup password from the QR sticker (decision #7). Never logged.
  bool ok = WiFi.softAP(gSsid.c_str(), gId ? gId->setupPassword.c_str() : nullptr, gApChannel);
  gDnsP = new DNSServer();
  gServerP = new SetupWebServer(80);
  registerRoutes();
  gDns.setErrorReplyCode(DNSReplyCode::NoError);
  gDns.start(53, "*", kApIp);  // every hostname -> the portal
  gServer.begin();
  gActive = true;
  gClientSeen = false;
  gChannelPicked = false;
  gStations = 0;
  LOGF("[portal] ap=on ssid=%s ok=%d\n", gSsid.c_str(), ok ? 1 : 0);
}

static void stopAp() {
  gServer.stop();
  gDns.stop();
  delete gServerP;
  delete gDnsP;
  gServerP = nullptr;
  gDnsP = nullptr;
  WiFi.softAPdisconnect(true);
  netSetApActive(false);
  netSetSavedWifiPaused(false);
  gActive = false;
  gHolding = false;
  if (gPhase != Phase::kTesting) {
    gPhase = Phase::kIdle;
    gForm = pt::Form{};
  }
#if defined(ESP32)
  gApp = PortalApp::kNone;
#endif
  LOGLN("[portal] ap=off");
}

static void registerRoutes() {
  platformCollectHeader(gServer, "Accept-Language");
  gServer.on("/", HTTP_GET, handleRoot);
  gServer.on("/connect", HTTP_POST, handleConnect);
  gServer.on("/status", HTTP_GET, handleStatus);
  // OS connectivity probes (Apple, Android, Windows): redirect so the portal pops up by itself.
  for (const char* p : {"/hotspot-detect.html", "/library/test/success.html", "/generate_204", "/gen_204",
                        "/connecttest.txt", "/ncsi.txt", "/redirect", "/fwlink", "/canonical.html", "/success.txt"}) {
    gServer.on(p, redirectToPortal);
  }
  gServer.onNotFound(redirectToPortal);
}

void portalBegin(const Identity* id, uint32_t chipId, PortalSavedFn onSaved) {
  gId = id;
  gOnSaved = onSaved;
  std::string code = id && !id->shortCode.empty() ? id->shortCode : pt::fallbackShortCode(chipId);
  gSsid = pt::apSsid(AP_PREFIX, code);
}

void portalSetSavedSsid(const std::string& ssid) { gSavedSsid = ssid; }

void portalSetWanted(bool wanted, uint32_t nowMs) {
  bool hold = gHolding && static_cast<int32_t>(gHoldUntil - nowMs) > 0;
  if (gHolding && !hold) {
    gHolding = false;
    if (gPhase == Phase::kSuccess) gPhase = Phase::kIdle;  // don't show an old "all set" page later
  }
  bool on = wanted || hold || gPhase == Phase::kTesting;
  if (on && !gActive) {
    startAp();
    if (!netTesting()) startScan();
  } else if (!on && gActive) {
    stopAp();
  }
}

void portalReset() {
  if (gPhase == Phase::kTesting && !gTestPending) netTestEnd();
  gPhase = Phase::kIdle;
  gTestPending = false;
  gForm = pt::Form{};
  gHolding = false;
#if defined(ESP32)
  gApp = PortalApp::kNone;
#endif
}

bool portalActive() { return gActive; }
const std::string& portalApSsid() { return gSsid; }
bool portalClientSeen() { return gClientSeen; }
#if defined(ESP32)
bool portalPhoneBusy() {
  return gActive && (gAppPresent || (gStations > 0 && millis() - gLastActivity < 5UL * 60 * 1000));
}

bool portalSubmitFromApp(const pt::Form& form) {
  if (!gActive || gPhase == Phase::kTesting || gPhase == Phase::kSuccess || netTesting()) return false;
  gForm = form;
  gPhase = Phase::kTesting;  // from here on it is an ordinary attempt: the setup page shows "Connecting..." too
  gApp = PortalApp::kTesting;
  gTestPending = true;
  gTestStartAt = millis();
  LOGLN("[portal] testing new WiFi settings from the app");  // never log SSID, password, or address
  return true;
}

PortalApp portalAppResult(int& failure) {
  failure = gAppFailure;
  return gApp;
}

bool portalOthersTesting() { return gApp != PortalApp::kTesting && (gPhase == Phase::kTesting || netTesting()); }
bool portalOthersDone() { return gApp != PortalApp::kSuccess && gPhase == Phase::kSuccess; }

const std::vector<pt::Network>& portalNetworks(bool& scanning) {
  scanning = gScanning;
  return gNets;
}

void portalRescan() {
  if (gActive && !gScanning && gPhase != Phase::kTesting && !netTesting()) startScan();
}

int portalPhones() { return gActive ? gStations : 0; }

void portalAppPresent(bool present) {
  gAppPresent = present;
  if (present) gClientSeen = true;
}
#endif

void portalPoll(uint32_t nowMs) {
  if (!gActive) return;
  if (gScanning) collectScan();
  gDns.processNextRequest();
  gServer.handleClient();
  int stations = WiFi.softAPgetStationNum();
  if (stations != gStations) {
    if (stations > gStations) gLastActivity = millis();
    LOGF("[portal] phones on setup WiFi: %d\n", stations);
    gStations = stations;
  }
  if (!gClientSeen && stations > 0) gClientSeen = true;
  // Live clock: gLastActivity may be newer than nowMs (set by a request handled above), and an unsigned
  // difference would then wrap around.
#if defined(ESP32)
  if (gAppPresent) {
    netSetSavedWifiPaused(!netConnected());
  } else
#endif
    netSetSavedWifiPaused(pt::pauseSavedWifi(true, stations, netConnected(), millis() - gLastActivity));
  if (gPhase != Phase::kTesting) return;
  if (gTestPending) {
    if (static_cast<int32_t>(nowMs - gTestStartAt) < 0) return;
    gTestPending = false;
    netTestBegin(gForm.ssid, gForm.password);
    return;
  }
  NetTest t = netTestPoll(nowMs);
  if (t == NetTest::kConnected) {
    netTestEnd();
    gPhase = Phase::kSuccess;
    if (gOnSaved) gOnSaved(gForm);  // save only after the credentials worked
    gForm.password.assign(gForm.password.size(), '\0');
    gForm.password.clear();
    gHolding = true;
    gHoldUntil = nowMs + kHoldAfterSuccessMs;
    LOGF("[portal] new WiFi works (%s)\n", netTestReason());
#if defined(ESP32)
    if (gApp == PortalApp::kTesting) gApp = PortalApp::kSuccess;
#endif
  } else if (t == NetTest::kFailed) {
    netTestEnd();  // saved WiFi (if any) untouched
    gPhase = Phase::kFailed;
    gFailKey = netTestFailure() == 0 ? pt::kErrPassword : pt::kErrNotFound;
    gForm.password.assign(gForm.password.size(), '\0');
    gForm.password.clear();
    LOGF("[portal] new WiFi did not connect (%s); nothing saved\n", netTestReason());
#if defined(ESP32)
    if (gApp == PortalApp::kTesting) {  // the app shows this error; the setup page goes back to an empty form
      gApp = PortalApp::kFailed;
      gAppFailure = netTestFailure();
      gPhase = Phase::kIdle;
      core::appsetup::wipe(gForm);
    }
#endif
  }
}
