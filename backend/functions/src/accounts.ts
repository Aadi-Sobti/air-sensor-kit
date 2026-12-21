// ProseFire Alerts accounts (2026-12-20): optional Google / Apple sign-in so a person's sensor list is the same on all
// their devices (phone, tablet, web). Signing in is never needed for alerts; without it everything stays on the device.
//
//   GET    /api/v1/account                  the saved list ({sensors: [], updatedAt: null} before the first save)
//   PUT    /api/v1/account  {sensors: [...]} replace the saved list
//   DELETE /api/v1/account                  delete the saved list AND the sign-in account (App Store rule 5.1.1(v))
//
// Every request carries "Authorization: Bearer <Firebase ID token>" (Firebase Auth); the uid comes only from the
// verified token. What is stored is what the app already keeps on the device: sensor codes / chip IDs, alert levels and
// optional names. No location. Push subscriptions stay per device (alert_subs), not per account.
//
// Data (server only; Firestore rules deny every client): app_accounts/{uid}: sensors[], updatedAt.
import { Firestore, Timestamp } from "firebase-admin/firestore";

import { ALERTS, parseLevel } from "./alerts";
import { logEvent, logWarn } from "./lib/redact";

export const ACCOUNTS = {
  maxBodyBytes: 16384,
  maxSensors: ALERTS.maxSensorsPerToken, // same limit as the app (kMaxSensors) and push subscriptions
  maxNameLength: 60,
};

/** One saved sensor, in the app's own format (lib/models.dart WatchedSensor.toJson). */
export interface SavedSensor {
  source: "prosefire" | "madavi";
  id: string;
  level: { key: string; above: number };
  name: string | null;
}

/** Same rules as the app's normalizeCode / normalizeChipId (lib/models.dart). */
export function normalizeSensor(v: unknown): SavedSensor | null {
  if (!v || typeof v !== "object" || Array.isArray(v)) return null;
  const o = v as Record<string, unknown>;
  if (typeof o.id !== "string") return null;
  let id: string;
  if (o.source === "prosefire") {
    id = o.id.trim().toUpperCase().replace(/[\s-]/g, "");
    if (!/^[A-Z0-9]{4,12}$/.test(id)) return null;
  } else if (o.source === "madavi") {
    const m = o.id.trim().toLowerCase().replace(/ /g, "").match(/^(?:esp8266-)?(\d{1,10})$/);
    if (!m) return null;
    id = `esp8266-${m[1]}`;
  } else {
    return null;
  }
  const l = o.level as Record<string, unknown> | null | undefined;
  const lvl = l && typeof l === "object" ? parseLevel(l.key, l.above) : null;
  if (!lvl) return null;
  let name: string | null = null;
  if (typeof o.name === "string" && o.name.trim()) name = o.name.trim().slice(0, ACCOUNTS.maxNameLength);
  else if (o.name !== undefined && o.name !== null) return null;
  return { source: o.source, id, level: { key: lvl.level, above: lvl.above }, name };
}

/** A whole list: every entry valid, no repeats, at most maxSensors. Null when anything is wrong (nothing is saved). */
export function parseSensorList(v: unknown): SavedSensor[] | null {
  if (!Array.isArray(v) || v.length > ACCOUNTS.maxSensors) return null;
  const out: SavedSensor[] = [];
  const seen = new Set<string>();
  for (const x of v) {
    const s = normalizeSensor(x);
    if (!s || seen.has(`${s.source}:${s.id}`)) return null;
    seen.add(`${s.source}:${s.id}`);
    out.push(s);
  }
  return out;
}

export interface AccountDeps {
  /** The uid of a valid, unrevoked Firebase ID token, or null. */
  verify: (idToken: string) => Promise<string | null>;
  /** Deletes the Firebase Auth user (sign-in account). */
  deleteUser: (uid: string) => Promise<void>;
}
export interface AccountRequest { method: string; authorization?: string; rawBody?: Buffer }
export interface AccountResponse { status: number; body: Record<string, unknown> }

export async function handleAccount(db: Firestore, deps: AccountDeps, req: AccountRequest, nowMs = Date.now()): Promise<AccountResponse> {
  if (!["GET", "PUT", "DELETE"].includes(req.method)) return { status: 405, body: { ok: false, error: "method_not_allowed" } };
  const m = (req.authorization ?? "").match(/^Bearer ([A-Za-z0-9._-]{20,4096})$/);
  let uid: string | null = null;
  if (m) {
    try {
      uid = await deps.verify(m[1]);
    } catch {
      uid = null;
    }
  }
  if (!uid) return { status: 401, body: { ok: false, error: "not_signed_in" } };
  const ref = db.doc(`app_accounts/${uid}`);

  if (req.method === "GET") {
    const doc = await ref.get();
    const sensors = doc.exists ? parseSensorList(doc.get("sensors")) ?? [] : [];
    const at = doc.exists ? (doc.get("updatedAt") as Timestamp | undefined)?.toMillis() ?? null : null;
    return { status: 200, body: { ok: true, sensors, updatedAt: at } };
  }

  if (req.method === "DELETE") {
    await ref.delete();
    try {
      await deps.deleteUser(uid);
    } catch (e) {
      const code = (e as { code?: string }).code;
      if (code !== "auth/user-not-found") {
        logWarn("account_delete_error", { error: String(code ?? (e as Error)?.message ?? e).slice(0, 80) });
        return { status: 503, body: { ok: false, error: "try_again" } };
      }
    }
    logEvent("account_deleted", {});
    return { status: 200, body: { ok: true } };
  }

  if (!req.rawBody || req.rawBody.length > ACCOUNTS.maxBodyBytes) return { status: 400, body: { ok: false, error: "bad_json" } };
  let b: unknown;
  try {
    b = JSON.parse(req.rawBody.toString("utf8"));
  } catch {
    return { status: 400, body: { ok: false, error: "bad_json" } };
  }
  const sensors = b && typeof b === "object" && !Array.isArray(b) ? parseSensorList((b as Record<string, unknown>).sensors) : null;
  if (!sensors) return { status: 400, body: { ok: false, error: "bad_sensors" } };
  await ref.set({ sensors, updatedAt: Timestamp.fromMillis(nowMs) });
  logEvent("account_saved", { sensors: sensors.length });
  return { status: 200, body: { ok: true, updatedAt: nowMs } };
}
