// Sensor IDs: "esp8266-<chip ID>" (NodeMCU, v1 kits) or "esp32-<number>" (custom sensor board, from the last 4 bytes of
// its WiFi address). Must match the firmware (firmware/lib/core/src/device_id.cpp) and web/src/improvClient.ts.
const DEVICE_ID_RE = /^esp(?:8266|32)-(\d{1,10})$/;

export function isDeviceId(s: string): boolean {
  return DEVICE_ID_RE.test(s);
}

/** The number in the ID, for the fallback short code. NaN if it isn't a sensor ID. */
export function chipNumber(id: string): number {
  const m = DEVICE_ID_RE.exec(id);
  return m ? Number(m[1]) : NaN;
}
