// HTTPS connections for uploads and updates on the ESP32-C3: only our pinned root certificates are trusted, the server
// name must match, and the certificates must be within their dates.
#pragma once
#include <NetworkClientSecure.h>

class PinnedClient : public NetworkClientSecure {
 public:
  PinnedClient();
  // HTTPClient connects through this one (it is virtual), so no request can skip the date check.
  int connect(const char* host, uint16_t port, int32_t timeoutMs) override;
  bool datesFailed() const { return datesFailed_; }

  // Waits up to stallMs for data and reads what is there. 0 = nothing came, or the connection ended. Use this instead of
  // the core's readBytes()/getString(): over TLS the first gives up at the first short gap in the data, and the second
  // waits forever if the connection dies silently.
  size_t readSome(uint8_t* buf, size_t max, uint32_t stallMs);
  // A small response body: up to `size` bytes (-1 = unknown length), at most `max`, within 15 s.
  String readBody(int size, size_t max);

 private:
  bool datesFailed_ = false;
};
