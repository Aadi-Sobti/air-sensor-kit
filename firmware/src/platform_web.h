// The setup page's web server on the two chips (see platform.h). Separate, because including the web server library
// everywhere changes the order the v1 (ESP8266) image is linked in; this way it stays byte-for-byte the same.
#pragma once
#if defined(ESP32)
#include <WebServer.h>

#include <string>

using SetupWebServer = WebServer;
inline void platformSendPage(SetupWebServer& s, const std::string& html) {
  s.send_P(200, "text/html; charset=utf-8", html.c_str(), html.size());  // sent from the buffer, no copy
}
inline void platformCollectHeader(SetupWebServer& s, const char* name) {
  const char* keys[] = {name};
  s.collectHeaders(keys, 1);
}
#else
#include <ESP8266WebServer.h>

using SetupWebServer = ESP8266WebServer;
// Macros, not functions, for the same reason.
#define platformSendPage(s, html) \
  (s).send(200, "text/html; charset=utf-8", (html).c_str(), (html).size())  // sent from the buffer, no copy
#define platformCollectHeader(s, name) (s).collectHeaders(name)
#endif
