// ProseFire Alerts (founder decision 2026-12-01): push alerts when a sensor's corrected PM2.5 goes above a level the
// person chose. No accounts and no location: the app sends only its Firebase Cloud Messaging (FCM) token, a public
// sensor code and a level.
//
//   POST   /api/v1/alerts  {token, code, level, ugm3?, lang?}  subscribe (or change the level)
//   DELETE /api/v1/alerts  {token, code?}                      unsubscribe one sensor (or every sensor, with no code)
//
// Data (server only; Firestore rules deny every client):
//   alert_subs/{sha256(token)}: token, lang, devices[] (for array-contains queries), sensors{deviceId: SubEntry},
//                               createdAt, updatedAt, expireAt (TTL; the app re-subscribes at least daily)
//   alert_attempts/{ipKey}_{hour}: per-IP request counter (rate limit), expireAt (TTL)
//   public_sensors/{id}.alertMin / .alertWatch: a per-sensor summary so the 5-minute publish job only reads
//     subscriptions when a reading is above someone's level, or someone's alert still has to clear.
//
// Evaluation (runs inside the publish job, after the snapshot): see stepAlert(). Never on offline/stale sensors (the
// publish job passes only fresh corrected readings), hysteresis (an alert clears only after the reading stays at or
// below the level for ALERTS.clearAfterMs), and at most one alert per sensor per person per ALERTS.minReAlertMs.
// Safety (non-negotiable): every alert says it is not a smoke alarm and doesn't replace official warnings or
// evacuation orders, and never uses the word "fire" (one sensor's spike is never a confirmed fire).
import { createHash } from "node:crypto";

import { FieldPath, FieldValue, Firestore, Timestamp } from "firebase-admin/firestore";

import { ALERT_CATEGORY_ABOVE, AlertCategory, aqiFromPm25, category, isAbove } from "./lib/aqi";
import { sha256Hex } from "./lib/hmac";
import { logEvent, logWarn } from "./lib/redact";

export const ALERTS = {
  maxBodyBytes: 4096,
  maxSensorsPerToken: 20,
  perIpPerHour: 120, // every request counts (subscribe + unsubscribe); the app syncs at most once a day per sensor
  ttlDays: 60, // a phone that stops opening the app stops getting alerts after 60 days
  clearAfterMs: 30 * 60e3, // hysteresis: below the level for 30 min before the alert clears
  minReAlertMs: 3 * 3600e3, // at most one alert per sensor per person every 3 h
  customMin: 1,
  customMax: 500,
  sendBatch: 500, // FCM sendEach limit
};

export type AlertLevel = AlertCategory | "custom";
export interface SubEntry {
  code: string;
  level: AlertLevel;
  above: number; // µg/m³: alert when the corrected PM2.5 is above this
  state: "clear" | "above";
  belowSince: number | null; // ms
  lastAlertAt: number | null; // ms
}

export interface AlertMessage { token: string; title: string; body: string; data: Record<string, string> }
/** "invalid" = FCM says the token is gone or malformed (the subscription is deleted); "error" = try again next run. */
export type SendResult = "ok" | "invalid" | "error";
export type AlertSender = (msgs: AlertMessage[]) => Promise<SendResult[]>;

export function tokenId(token: string): string {
  return createHash("sha256").update(token).digest("hex");
}
/**
 * What the app sends as "token": the ID FCM delivers to. firebase_messaging 17 (register()/onRegistered) gives a
 * Firebase Installation ID (FID, 22 URL-safe characters; firebase-admin 14 sends to it as `fid`); older apps send a
 * registration token (URL-safe characters plus ":", ~150-200 characters; `token`, deprecated in firebase-admin 14).
 */
export function isFcmToken(t: unknown): t is string {
  return typeof t === "string" && t.length >= 20 && t.length <= 1024 && /^[A-Za-z0-9_:-]+$/.test(t);
}
export function isFid(t: string): boolean {
  return /^[A-Za-z0-9_-]{22}$/.test(t);
}
export function parseLevel(level: unknown, ugm3: unknown): { level: AlertLevel; above: number } | null {
  if (typeof level === "string" && Object.prototype.hasOwnProperty.call(ALERT_CATEGORY_ABOVE, level)) {
    return { level: level as AlertCategory, above: ALERT_CATEGORY_ABOVE[level as AlertCategory] };
  }
  if (level === "custom" && typeof ugm3 === "number" && Number.isFinite(ugm3) && ugm3 >= ALERTS.customMin && ugm3 <= ALERTS.customMax) {
    return { level: "custom", above: Math.round(ugm3 * 10) / 10 };
  }
  return null;
}

/** One 5-minute step of one person's alert for one sensor, given a FRESH corrected PM2.5. Pure (unit-tested). */
export function stepAlert(e: SubEntry, pm: number, nowMs: number): { next: SubEntry; send: boolean } {
  if (isAbove(pm, e.above)) {
    if (e.state === "above") return { next: e.belowSince === null ? e : { ...e, belowSince: null }, send: false };
    const allowed = e.lastAlertAt === null || nowMs - e.lastAlertAt >= ALERTS.minReAlertMs;
    // Inside the re-alert interval: stay "clear" and check again next run (sent once the interval has passed).
    return allowed ? { next: { ...e, state: "above", belowSince: null, lastAlertAt: nowMs }, send: true } : { next: e, send: false };
  }
  if (e.state !== "above") return { next: e, send: false };
  if (e.belowSince === null) return { next: { ...e, belowSince: nowMs }, send: false };
  if (nowMs - e.belowSince >= ALERTS.clearAfterMs) return { next: { ...e, state: "clear", belowSince: null }, send: false };
  return { next: e, send: false };
}

const CAT_NAMES = {
  en: { good: "Good", moderate: "Moderate", usg: "Unhealthy for Sensitive Groups", unhealthy: "Unhealthy",
    very_unhealthy: "Very Unhealthy", hazardous: "Hazardous" },
  es: { good: "Buena", moderate: "Moderada", usg: "Insalubre para grupos sensibles", unhealthy: "Insalubre",
    very_unhealthy: "Muy insalubre", hazardous: "Peligrosa" },
};
export const SAFETY_LINE = {
  en: "This is not a smoke alarm. It does not replace official warnings or evacuation orders.",
  es: "Esto no es una alarma de humo. No reemplaza los avisos oficiales ni las órdenes de evacuación.",
};

/** The push text. Never says "fire"; always carries the safety line. */
export function alertText(lang: "en" | "es", code: string, pm: number, e: SubEntry): { title: string; body: string } {
  const names = CAT_NAMES[lang];
  const cat = names[category(aqiFromPm25(pm)).key];
  const v = pm.toFixed(1);
  if (lang === "es") {
    const lvl = e.level === "custom" ? `${e.above} µg/m³` : `${names[e.level]}, más de ${e.above} µg/m³`;
    return { title: `Alerta de aire: sensor ${code}`,
      body: `El PM2.5 está en ${v} µg/m³ (${cat}), por encima de tu nivel (${lvl}). ${SAFETY_LINE.es}` };
  }
  const lvl = e.level === "custom" ? `${e.above} µg/m³` : `${names[e.level]}, above ${e.above} µg/m³`;
  return { title: `Air alert: sensor ${code}`, body: `PM2.5 is ${v} µg/m³ (${cat}), above your level (${lvl}). ${SAFETY_LINE.en}` };
}

/** Recomputes a sensor's summary (lowest level, any alert still active) from its subscriptions. */
export async function refreshSummary(db: Firestore, deviceId: string): Promise<void> {
  const subs = await db.collection("alert_subs").where("devices", "array-contains", deviceId).get();
  let min: number | null = null;
  let watch = false;
  subs.forEach((d) => {
    const e = (d.get("sensors") ?? {})[deviceId] as SubEntry | undefined;
    if (!e) return;
    if (min === null || e.above < min) min = e.above;
    if (e.state === "above") watch = true;
  });
  const pub = await db.doc(`public_sensors/${deviceId}`).get();
  if (pub.exists && (pub.get("alertMin") !== min || pub.get("alertWatch") !== watch)) {
    await pub.ref.set({ alertMin: min, alertWatch: watch }, { merge: true });
  }
}

export interface AlertsRequest { method: string; rawBody?: Buffer; ip: string }
export interface AlertsResponse { status: number; body: Record<string, unknown> }

function bodyJson(req: AlertsRequest): Record<string, unknown> | null {
  if (!req.rawBody || req.rawBody.length > ALERTS.maxBodyBytes) return null;
  try {
    const v = JSON.parse(req.rawBody.toString("utf8"));
    return v && typeof v === "object" && !Array.isArray(v) ? v : null;
  } catch {
    return null;
  }
}

/** Per-IP request limit, counted in a transaction (like the owner-code check); fails closed. */
async function overLimit(db: Firestore, pepper: string, ip: string, nowMs: number): Promise<boolean> {
  const hour = Math.floor(nowMs / 3600e3);
  const ref = db.doc(`alert_attempts/${sha256Hex(`${pepper}:alerts-ip:${ip}`).slice(0, 32)}_${hour}`); // IPs are not stored as-is
  try {
    const n = await db.runTransaction(async (tx) => {
      const cur = Number((await tx.get(ref)).get("n") ?? 0) + 1;
      tx.set(ref, { n: cur, expireAt: Timestamp.fromMillis((hour + 2) * 3600e3) }, { merge: true });
      return cur;
    });
    return n > ALERTS.perIpPerHour;
  } catch {
    return true;
  }
}

export async function handleAlerts(db: Firestore, cfg: { pepper: string }, req: AlertsRequest, nowMs = Date.now()): Promise<AlertsResponse> {
  if (req.method !== "POST" && req.method !== "DELETE") return { status: 405, body: { ok: false, error: "method_not_allowed" } };
  if (await overLimit(db, cfg.pepper, req.ip, nowMs)) return { status: 429, body: { ok: false, error: "rate_limited" } };
  const b = bodyJson(req);
  if (!b) return { status: 400, body: { ok: false, error: "bad_json" } };
  if (!isFcmToken(b.token)) return { status: 400, body: { ok: false, error: "bad_token" } };
  const token = b.token;
  const ref = db.doc(`alert_subs/${tokenId(token)}`);
  const hasCode = b.code !== undefined && b.code !== null;
  const code = String(b.code ?? "").trim().toUpperCase();
  if ((req.method === "POST" || hasCode) && !/^[A-Z0-9]{4,12}$/.test(code)) return { status: 400, body: { ok: false, error: "bad_code" } };

  if (req.method === "DELETE") {
    const touched = await db.runTransaction(async (tx) => {
      const doc = await tx.get(ref);
      if (!doc.exists || doc.get("token") !== token) return [] as string[];
      const sensors = { ...(doc.get("sensors") ?? {}) } as Record<string, SubEntry>;
      const drop = hasCode ? Object.keys(sensors).filter((id) => sensors[id].code === code) : Object.keys(sensors);
      drop.forEach((id) => delete sensors[id]);
      if (!Object.keys(sensors).length) tx.delete(ref);
      else tx.update(ref, { sensors, devices: Object.keys(sensors), updatedAt: Timestamp.fromMillis(nowMs) }); // replaces both fields
      return drop;
    });
    for (const id of touched) await refreshSummary(db, id);
    logEvent("alerts_unsubscribe", { sensors: touched.length });
    return { status: 200, body: { ok: true } }; // same answer whether or not it existed
  }

  const lvl = parseLevel(b.level, b.ugm3);
  if (!lvl) return { status: 400, body: { ok: false, error: "bad_level" } };
  const lang = b.lang === "es" ? "es" : "en";
  const q = await db.collection("public_sensors").where("code", "==", code).limit(1).get();
  if (q.empty) return { status: 404, body: { ok: false, error: "not_found" } };
  const deviceId = q.docs[0].id;
  const result = await db.runTransaction(async (tx) => {
    const doc = await tx.get(ref);
    const sensors = { ...((doc.exists ? doc.get("sensors") : null) ?? {}) } as Record<string, SubEntry>;
    const old = sensors[deviceId];
    if (!old && Object.keys(sensors).length >= ALERTS.maxSensorsPerToken) return "too_many" as const;
    // Same level: keep its state (re-subscribing daily must not reset the hysteresis). New level: start clear.
    sensors[deviceId] = old && old.above === lvl.above
      ? { ...old, code, level: lvl.level }
      : { code, level: lvl.level, above: lvl.above, state: "clear", belowSince: null, lastAlertAt: old?.lastAlertAt ?? null };
    tx.set(ref, {
      token, lang, sensors, devices: Object.keys(sensors),
      createdAt: doc.exists ? doc.get("createdAt") ?? Timestamp.fromMillis(nowMs) : Timestamp.fromMillis(nowMs),
      updatedAt: Timestamp.fromMillis(nowMs), expireAt: Timestamp.fromMillis(nowMs + ALERTS.ttlDays * 86400e3),
    });
    return "ok" as const;
  });
  if (result === "too_many") return { status: 400, body: { ok: false, error: "too_many_sensors" } };
  await refreshSummary(db, deviceId);
  logEvent("alerts_subscribe", { device: deviceId, level: lvl.level });
  return { status: 200, body: { ok: true, code, level: lvl.level, above: lvl.above } };
}

export interface AlertCandidate {
  id: string; code: string; pm: number;
  alertMin?: number | null; alertWatch?: boolean; // the summary the publish job read (written back only if it changed)
}

/** Publish-job step: candidates are sensors with a FRESH corrected reading above their lowest level, or an active alert. */
export async function evaluateAlerts(db: Firestore, send: AlertSender | undefined, candidates: AlertCandidate[], nowMs: number):
  Promise<{ sent: number; dropped: number; failed: number }> {
  const out = { sent: 0, dropped: 0, failed: 0 };
  type Pending = { docId: string; deviceId: string; prev: SubEntry; next: SubEntry; msg?: AlertMessage };
  const pending: Pending[] = [];
  const seen = new Map<string, { docId: string; e: SubEntry }[]>(); // per candidate: every subscription read
  for (const c of candidates) {
    try {
      const subs = await db.collection("alert_subs").where("devices", "array-contains", c.id).get();
      const list: { docId: string; e: SubEntry }[] = [];
      subs.forEach((d) => {
        const e = (d.get("sensors") ?? {})[c.id] as SubEntry | undefined;
        if (!e) return;
        list.push({ docId: d.id, e });
        const r = stepAlert(e, c.pm, nowMs);
        if (r.send) {
          if (!send) return; // push not set up: leave it "clear" so it is sent once push works
          const lang = d.get("lang") === "es" ? "es" : "en";
          const text = alertText(lang, c.code, c.pm, e);
          pending.push({ docId: d.id, deviceId: c.id, prev: e, next: r.next,
            msg: { token: String(d.get("token")), ...text, data: { type: "pm_above", code: c.code, pm: c.pm.toFixed(1) } } });
        } else if (r.next !== e) {
          pending.push({ docId: d.id, deviceId: c.id, prev: e, next: r.next });
        }
      });
      seen.set(c.id, list);
    } catch (e) {
      logWarn("alerts_eval_error", { device: c.id, error: String((e as Error)?.message ?? e).slice(0, 120) });
    }
  }
  // Send first; a state change to "above" is saved only for alerts FCM accepted (errors are retried next run).
  const withMsg = pending.filter((p) => p.msg);
  const results = new Map<Pending, SendResult>();
  for (let i = 0; i < withMsg.length; i += ALERTS.sendBatch) {
    const chunk = withMsg.slice(i, i + ALERTS.sendBatch);
    let res: SendResult[];
    try {
      res = await send!(chunk.map((p) => p.msg!));
    } catch {
      res = chunk.map(() => "error" as const);
    }
    chunk.forEach((p, j) => results.set(p, res[j] ?? "error"));
  }
  const gone = new Set<string>();
  for (const [p, r] of results) {
    if (r === "invalid") gone.add(p.docId);
    else if (r === "ok") out.sent++;
    else out.failed++;
  }
  const others = new Set<string>(); // non-candidate sensors a dropped subscription also covered
  for (const docId of gone) {
    try {
      const ref = db.doc(`alert_subs/${docId}`);
      ((await ref.get()).get("devices") as string[] | undefined ?? []).forEach((id) => { if (!seen.has(id)) others.add(id); });
      await ref.delete();
      out.dropped++;
    } catch { /* next run */ }
  }
  const final = new Map<string, SubEntry>(); // `${docId}|${deviceId}` -> state after this run
  for (const p of pending) {
    if (gone.has(p.docId) || (p.msg && results.get(p) !== "ok")) continue;
    try {
      await db.doc(`alert_subs/${p.docId}`).update(new FieldPath("sensors", p.deviceId), p.next, "updatedAt", FieldValue.serverTimestamp());
      final.set(`${p.docId}|${p.deviceId}`, p.next);
    } catch { /* deleted meanwhile, or next run */ }
  }
  // Summaries from what was just read (no second query); written only when they changed.
  for (const c of candidates) {
    const list = seen.get(c.id);
    if (!list) continue;
    let min: number | null = null;
    let watch = false;
    for (const { docId, e } of list) {
      if (gone.has(docId)) continue;
      const st = final.get(`${docId}|${c.id}`) ?? e;
      if (min === null || st.above < min) min = st.above;
      if (st.state === "above") watch = true;
    }
    if (min !== (c.alertMin ?? null) || watch !== (c.alertWatch === true)) {
      try {
        await db.doc(`public_sensors/${c.id}`).set({ alertMin: min, alertWatch: watch }, { merge: true });
      } catch { /* next run */ }
    }
  }
  for (const id of others) {
    try {
      await refreshSummary(db, id);
    } catch { /* next run */ }
  }
  return out;
}

/** FCM error codes that mean the token will never work again (drop the subscription). Source (checked 2026-12-01):
 * https://firebase.google.com/docs/cloud-messaging/manage-tokens ("UNREGISTERED (HTTP 404)" / invalid token) and the
 * Admin SDK error list https://firebase.google.com/docs/cloud-messaging/send/admin-sdk#admin-sdk-error-reference .
 * "messaging/invalid-argument" is NOT treated as invalid: it can also mean a bad payload, and dropping everyone's
 * subscription for our own bug would be worse than a retry. "messaging/installation-id-not-registered" is the FID
 * version of "not registered" (firebase-admin 14.5.1, lib/messaging/error.js + messaging-errors-internal.js). */
export const FCM_INVALID_TOKEN_CODES = new Set(["messaging/registration-token-not-registered", "messaging/invalid-registration-token",
  "messaging/installation-id-not-registered"]);
