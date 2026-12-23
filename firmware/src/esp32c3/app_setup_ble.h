// Setup from the phone app over Bluetooth, on the custom sensor board only (docs/USER_FLOW.md Part 2, way C). An extra
// choice next to the setup page and the USB setup; all three end in the same test-then-save path (setup_portal.h).
// NOT TESTED ON HARDWARE: no board exists yet (hardware/sensor-pcb/README.md, first-board test list).
#pragma once
#include <stdint.h>

#include "identity.h"

void appSetupBegin(const Identity* id);
// Every loop, right after portalSetWanted(): switches Bluetooth on and off and passes messages to the setup path.
void appSetupPoll(uint32_t nowMs);
