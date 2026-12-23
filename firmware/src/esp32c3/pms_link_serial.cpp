// Dust sensor link on the custom sensor board: hardware serial port 1, plus the sensor's SET and RESET lines.
#include <Arduino.h>

#include "config.h"
#include "pms_link.h"

namespace {
class SerialPmsLink : public PmsLink {
 public:
  void begin() override {
    pinMode(PIN_PMS_SET, OUTPUT);
    digitalWrite(PIN_PMS_SET, HIGH);  // running
    // Restart the sensor together with the board, so it can't be left asleep or half-way through a command. It costs
    // nothing: the first 30 s after every start are thrown away as warm-up anyway.
    pinMode(PIN_PMS_RESET, OUTPUT);
    digitalWrite(PIN_PMS_RESET, LOW);
    delay(10);
    digitalWrite(PIN_PMS_RESET, HIGH);
    Serial1.begin(PMS_BAUD, SERIAL_8N1, PIN_PMS_RX, PIN_PMS_TX);
  }
  int available() override { return Serial1.available(); }
  int read() override { return Serial1.read(); }
  void write(const uint8_t* b, size_t n) override { Serial1.write(b, n); }
  const char* name() const override { return "pms5003"; }
};
SerialPmsLink gSerialLink;
}  // namespace

PmsLink& realPmsLink() { return gSerialLink; }
