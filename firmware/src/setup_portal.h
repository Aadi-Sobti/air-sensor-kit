// Phone setup path: the sensor's own WPA2 access point + captive portal (decision #7: password on the QR sticker).
#pragma once
#include <stdint.h>

#include <string>
#include <vector>

#include "identity.h"
#include "portal.h"

// Called after the phone user's WiFi credentials connected (caller saves WiFi + setup info).
typedef void (*PortalSavedFn)(const core::portal::Form& form);

void portalBegin(const Identity* id, uint32_t chipId, PortalSavedFn onSaved);
// Bring the AP up/down as the state machine wants (plus a short hold after success so the phone sees it).
void portalSetWanted(bool wanted, uint32_t nowMs);
void portalPoll(uint32_t nowMs);
bool portalActive();
#if defined(ESP32)
bool portalPhoneBusy();  // a phone is using the setup page (active in the last 5 minutes) or the app is connected

// Setup from the phone app over Bluetooth uses the same test-then-save path as the setup page, so only one attempt can
// run at a time whichever way it was started. (src/esp32c3/app_setup_ble.cpp)
enum class PortalApp { kNone, kTesting, kSuccess, kFailed };  // the app's own attempt; kNone = it hasn't made one
bool portalSubmitFromApp(const core::portal::Form& form);  // false: another attempt is running or has just worked
PortalApp portalAppResult(int& failure);                   // failure: netTestFailure()
bool portalOthersTesting();                                // the setup page or USB is testing a password
bool portalOthersDone();                                   // the setup page has just set this sensor up
const std::vector<core::portal::Network>& portalNetworks(bool& scanning);
void portalRescan();
int portalPhones();  // phones on the setup WiFi
void portalAppPresent(bool present);  // the app is connected and has proved the setup password: treat it like a phone
#endif
bool portalClientSeen();  // a phone joined since the AP opened (stops the idle timeout)
const std::string& portalApSsid();
void portalReset();
void portalSetSavedSsid(const std::string& ssid);  // home network to match the setup WiFi's channel to  // FLASH long-press: forget any in-progress or finished phone setup
