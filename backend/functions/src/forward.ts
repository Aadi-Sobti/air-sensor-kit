// Forwarding to Sensor.Community (M8, flag OFF until the founder confirms with them) and to Madavi, Sensor.Community's
// graph server (founder decision 2026-11-30: test sensor first, MADAVI_FORWARD in index.ts).
// Facts verified 2026-11-21:
//  - Push API (https://github.com/opendata-stuttgart/meta/wiki/EN-APIs): POST
//    https://api.sensor.community/v1/push-sensor-data/ with headers X-Sensor: esp8266-<chipid>, X-Pin, Content-Type
//    JSON; body {software_version, sensordatavalues:[{value_type, value}]}; values as strings; "Don't send a
//    timestamp with the data. This should be set by the server." PMS1003-7003: X-Pin 1, P1 = PM10, P2 = PM2.5.
//  - airrohr firmware (opendata-stuttgart/sensors-software, GPL-3; read for facts only, no code copied):
//    defines.h "#define PMS_API_PIN 1"; it reads frame bytes 10-15 (Plantower data 4-6 = PM1/PM2.5/PM10 under
//    atmospheric environment) and sends them as P0/P2/P1. We send the same ATM fields.
// Privacy: no location is sent here (Sensor.Community gets a location only at registration; use the public cell).
// Readings older than MAX_AGE are not sent, because Sensor.Community stamps the arrival time.
// Madavi facts verified 2026-11-30 (airrohr master e43cf8f, GPL-3, read for facts only, no code copied):
//  - ext_def.h L56-63: host api-rrd.madavi.de, path /data.php (HTTPS works on that host; we never use plain HTTP).
//  - airrohr-firmware.ino L5784-5792: the Madavi call passes pin 0, so no X-PIN header; X-Sensor esp8266-<chipid>.
//  - L3130-3148, L3722-3724: Madavi gets ONE body with sensor-prefixed value types (PMS_P0/PMS_P1/PMS_P2), while
//    Sensor.Community gets the prefix stripped. Madavi files data under whatever X-Sensor arrives (no sign-up;
//    madavi-api data.php, 2018). Graphs: https://api-rrd.madavi.de/grafana/d/GUaL5aZMz/pm-sensors?var-chipID=<id>
//  - airrohr also sends its MAC (X-MAC-ID), WiFi signal and timing fields; we send none of them (not needed).
// Madavi publishes no terms, data license or retention policy (checked 2026-11-30): data sent there is public by
// chip ID and can't be deleted by us. That is why it is opt-in per device until the founder turns it on for all.
import { isDeviceId } from "./lib/deviceId";
import { logEvent, logWarn } from "./lib/redact";
import { Reading } from "./lib/payload";

export const SC_URL = "https://api.sensor.community/v1/push-sensor-data/";
export const SC = { pin: "1", maxAgeS: 5 * 60, timeoutMs: 15000, enqueueTimeoutMs: 2000 };

export const MADAVI_URL = "https://api-rrd.madavi.de/data.php";
// Short timeout: Madavi is a volunteer server with no service guarantee, and a hung POST bills worker time and
// holds the task (and any Sensor.Community send in it) until it gives up.
export const MADAVI = { timeoutMs: 5000 };

/** Where a queued reading goes. A task queued before Madavi existed has no `dests` and means Sensor.Community only. */
export type Dest = "sc" | "madavi";
export interface ScTask { deviceId: string; fw: string; pm1: number; pm25: number; pm10: number; ts: number; dests?: Dest[] }

/**
 * MADAVI_FORWARD setting: "" = off, "all" = every OUTDOOR sensor, otherwise a comma-separated list of device IDs
 * (test sensors; sent even when marked inside, because the founder listed them on purpose). Junk entries are ignored.
 */
export interface MadaviSetting { all: boolean; devices: Set<string> }
export function parseMadaviSetting(raw: string | undefined): MadaviSetting {
  const v = (raw ?? "").trim();
  if (v === "all") return { all: true, devices: new Set() };
  const ids = v.split(",").map((x) => x.trim()).filter(isDeviceId);
  return { all: false, devices: new Set(ids) };
}

/** The newest reading if it's fresh enough to be stamped "now" by Sensor.Community; else null. */
export function taskFor(deviceId: string, fw: string, readings: Reading[], nowS: number): ScTask | null {
  if (!readings.length) return null;
  const r = readings.reduce((a, b) => (b.ts > a.ts ? b : a));
  if (nowS - r.ts > SC.maxAgeS || r.n === 0) return null;
  return { deviceId, fw, pm1: r.pm1_atm, pm25: r.pm25_atm, pm10: r.pm10_atm, ts: r.ts };
}

export function scRequest(t: ScTask): { url: string; headers: Record<string, string>; body: string } {
  return {
    url: SC_URL,
    headers: { "Content-Type": "application/json", "X-Sensor": t.deviceId, "X-Pin": SC.pin, "User-Agent": `ProseFire/${t.fw}` },
    body: JSON.stringify({
      software_version: `ProseFire-${t.fw}`,
      sensordatavalues: [
        { value_type: "P0", value: t.pm1.toFixed(2) },
        { value_type: "P1", value: t.pm10.toFixed(2) },
        { value_type: "P2", value: t.pm25.toFixed(2) },
      ],
    }),
  };
}

/** Madavi: same envelope as Sensor.Community, but one body with airrohr's prefixed PMS names and no X-Pin. */
export function madaviRequest(t: ScTask): { url: string; headers: Record<string, string>; body: string } {
  return {
    url: MADAVI_URL,
    headers: { "Content-Type": "application/json", "X-Sensor": t.deviceId, "User-Agent": `ProseFire/${t.fw}` },
    body: JSON.stringify({
      software_version: `ProseFire-${t.fw}`,
      sensordatavalues: [
        { value_type: "PMS_P0", value: t.pm1.toFixed(2) },
        { value_type: "PMS_P1", value: t.pm10.toFixed(2) },
        { value_type: "PMS_P2", value: t.pm25.toFixed(2) },
      ],
    }),
  };
}

export type HttpPost = (url: string, headers: Record<string, string>, body: string, timeoutMs?: number) => Promise<{ status: number }>;
export const httpPost: HttpPost = async (url, headers, body, timeoutMs = SC.timeoutMs) => {
  // redirect "manual": never follow a redirect (it could point to plain HTTP); a 3xx counts as not accepted.
  const r = await fetch(url, { method: "POST", headers, body, redirect: "manual", signal: AbortSignal.timeout(timeoutMs) });
  return { status: r.status };
};

export class RetryableError extends Error {}

/** Resolves (or rejects) within `ms`, so a slow Cloud Tasks call can't hold up a sensor's upload. */
export function withTimeout<T>(p: Promise<T>, ms: number): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`timed out after ${ms} ms`)), ms);
    p.then((v) => { clearTimeout(timer); resolve(v); }, (e) => { clearTimeout(timer); reject(e); });
  });
}

/**
 * Task handler body. Retries (throws RetryableError) only when Sensor.Community definitely did NOT accept the
 * reading (5xx / 429). Network errors and timeouts are not retried: the POST may already have been accepted, and
 * their API can't detect repeats, so a lost point is better than a duplicate. Readings older than SC.maxAgeS are
 * dropped (Sensor.Community stamps the arrival time; a late delivery would be mis-timed).
 */
export async function forwardOne(t: ScTask, post: HttpPost = httpPost, nowS = Math.floor(Date.now() / 1000)): Promise<"sent" | "stale" | "rejected" | "lost"> {
  if (nowS - t.ts > SC.maxAgeS) return "stale";
  const req = scRequest(t);
  let status: number;
  try {
    status = (await post(req.url, req.headers, req.body)).status;
  } catch (e) {
    logWarn("sc_forward_lost", { device: t.deviceId, error: String((e as Error)?.message ?? e).slice(0, 80) });
    return "lost";
  }
  if (status >= 200 && status < 300) {
    logEvent("sc_forward_ok", { device: t.deviceId, status });
    return "sent";
  }
  if (status === 429 || status >= 500) throw new RetryableError(`status ${status}`);
  logWarn("sc_forward_rejected", { device: t.deviceId, status }); // e.g. not registered there: don't retry
  return "rejected";
}

/**
 * Madavi is best effort: one try, never retried (a retry could duplicate a point that already arrived, and a missing
 * point is just a small gap in a graph). Never throws.
 */
export async function forwardMadavi(t: ScTask, post: HttpPost = httpPost, nowS = Math.floor(Date.now() / 1000)): Promise<"sent" | "stale" | "rejected" | "lost"> {
  if (nowS - t.ts > SC.maxAgeS) return "stale";
  const req = madaviRequest(t);
  try {
    const { status } = await post(req.url, req.headers, req.body, MADAVI.timeoutMs);
    if (status >= 200 && status < 300) {
      logEvent("madavi_forward_ok", { device: t.deviceId, status });
      return "sent";
    }
    logWarn("madavi_forward_rejected", { device: t.deviceId, status });
    return "rejected";
  } catch (e) {
    logWarn("madavi_forward_lost", { device: t.deviceId, error: String((e as Error)?.message ?? e).slice(0, 80) });
    return "lost";
  }
}

/**
 * Task handler: sends one reading to each destination in `t.dests` at the same time. Only Sensor.Community can make
 * the queue retry (RetryableError); Madavi is sent on the first attempt only (`retryCount` 0), so a Sensor.Community
 * retry never sends Madavi the same reading twice.
 */
export async function forwardTask(t: ScTask, retryCount = 0, post: HttpPost = httpPost, nowS = Math.floor(Date.now() / 1000)): Promise<void> {
  const dests = t.dests ?? ["sc"];
  const jobs: Promise<unknown>[] = [];
  if (dests.includes("madavi") && retryCount === 0) jobs.push(forwardMadavi(t, post, nowS));
  if (dests.includes("sc")) jobs.push(forwardOne(t, post, nowS));
  const results = await Promise.allSettled(jobs); // let Madavi finish even if Sensor.Community asks for a retry
  const failed = results.find((r): r is PromiseRejectedResult => r.status === "rejected");
  if (failed) throw failed.reason;
}
