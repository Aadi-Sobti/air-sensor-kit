// ProseFire Alerts (2026-12-01): subscribe/unsubscribe validation, alert evaluation (hysteresis, re-alert interval,
// stale sensors, invalid tokens) with a fake FCM sender, and the Madavi proxy with a fake fetch (never the real Madavi).
import { strict as assert } from "node:assert";

import { getApps, initializeApp } from "firebase-admin/app";
import { FieldPath, Firestore, getFirestore, Timestamp } from "firebase-admin/firestore";

import {
  AlertMessage, ALERTS, AlertsRequest, alertText, evaluateAlerts, handleAlerts, isFcmToken, isFid, parseLevel, SendResult, stepAlert,
  SubEntry, tokenId,
} from "../src/alerts";
import { ALERT_CATEGORY_ABOVE, aqiFromPm25, category } from "../src/lib/aqi";
import { DEFAULT_RH, epaCorrect } from "../src/lib/correction";
import { Fetcher } from "../src/lib/rh";
import { clearMadaviCache, handleMadavi, MadaviFetch, madaviQuery, parseFrames } from "../src/madavi";
import { deleteSensorData } from "../src/owner/api";
import { hourKeyUtc, runPublish } from "../src/publish";

const PROJECT = process.env.GCLOUD_PROJECT ?? "demo-prosefire";
const PEPPER = "test-pepper-0123456789abcdef0123456789abcdef";
const NOW = Date.UTC(2026, 11, 1, 15, 20, 0);
const MIN = 60e3;
let db: Firestore;
let n = 0;
let ipN = 0;

const tok = (s: string) => `fcm_${s}:APA91b${"x".repeat(140)}`;
const req = (method: string, body: unknown, ip?: string): AlertsRequest => ({
  method, ip: ip ?? `198.51.100.${++ipN % 250}`, rawBody: body === undefined ? undefined : Buffer.from(JSON.stringify(body)),
});
const call = (method: string, body: unknown, ip?: string, now = NOW) => handleAlerts(db, { pepper: PEPPER }, req(method, body, ip), now);

async function sensor(extra: Record<string, unknown> = {}): Promise<{ id: string; code: string }> {
  const id = `esp8266-${8800000 + ++n}`;
  const code = `AL${String(n).padStart(4, "0")}`;
  await db.doc(`public_sensors/${id}`).set({ code, indoor: false, placement: "placed", cell: null, center: null, ...extra });
  return { id, code };
}
/** A reading in the current hour; corrected value at the default RH (no station). */
async function reading(id: string, raw: number, atMs: number) {
  await db.doc(`readings_hourly/${id}_${hourKeyUtc(atMs)}`).set({
    deviceId: id, lastSeen: Timestamp.fromMillis(atMs), latest: { ts: Math.floor(atMs / 1000), pm25: raw, pm25a: raw },
    r: { [String(Math.floor(atMs / 1000))]: { pm25: raw } },
  });
}
const corrected = (raw: number) => Math.round(epaCorrect(raw, DEFAULT_RH) * 10) / 10;
/** Raw CF=1 value whose corrected value (default RH) is about `pm`. */
const rawFor = (pm: number) => (pm - 5.75 + 0.0862 * DEFAULT_RH) / 0.524;

function fakeSender(results: (m: AlertMessage) => SendResult = () => "ok") {
  const sent: AlertMessage[] = [];
  const send = async (msgs: AlertMessage[]) => {
    sent.push(...msgs);
    return msgs.map(results);
  };
  return { sent, send };
}
const entry = (o: Partial<SubEntry> = {}): SubEntry =>
  ({ code: "ABC123", level: "usg", above: 35.4, state: "clear", belowSince: null, lastAlertAt: null, ...o });

describe("alerts (unit)", () => {
  it("levels use the backend's EPA breakpoints, plus a custom µg/m³ number", () => {
    assert.deepEqual(ALERT_CATEGORY_ABOVE, { moderate: 9.0, usg: 35.4, unhealthy: 55.4, very_unhealthy: 125.4, hazardous: 225.4 });
    // "above usg's lower neighbour" is exactly where the AQI category changes
    assert.equal(category(aqiFromPm25(35.4)).key, "moderate");
    assert.equal(category(aqiFromPm25(35.5)).key, "usg");
    assert.deepEqual(parseLevel("usg", undefined), { level: "usg", above: 35.4 });
    assert.deepEqual(parseLevel("custom", 25.04), { level: "custom", above: 25 });
    assert.equal(parseLevel("good", undefined), null);
    assert.equal(parseLevel("custom", 0), null);
    assert.equal(parseLevel("custom", 501), null);
    assert.equal(parseLevel("custom", "30"), null);
    assert.equal(parseLevel("__proto__", undefined), null);
  });

  it("accepts FCM-shaped tokens only", () => {
    assert.ok(isFcmToken(tok("a")));
    assert.ok(isFcmToken("cR_7_3mXQ2GB7VCU2h6fHz")); // a Firebase Installation ID (firebase_messaging 17)
    assert.ok(isFid("cR_7_3mXQ2GB7VCU2h6fHz"));
    assert.equal(isFid(tok("a")), false);
    for (const bad of ["", "short", "has space " + "x".repeat(40), "x".repeat(1025), 42, null, "a/b" + "x".repeat(40)]) {
      assert.equal(isFcmToken(bad), false, String(bad));
    }
  });

  it("stepAlert: alert once, hysteresis before clearing, minimum re-alert interval", () => {
    let e = entry();
    let r = stepAlert(e, 20, NOW);
    assert.equal(r.send, false);
    assert.equal(r.next, e); // unchanged object = no write
    r = stepAlert(e, 35.4, NOW); // equal is not above
    assert.equal(r.send, false);
    r = stepAlert(e, 40, NOW);
    assert.equal(r.send, true);
    e = r.next;
    assert.equal(e.state, "above");
    assert.equal(stepAlert(e, 80, NOW + 5 * MIN).send, false); // still above: no repeat
    r = stepAlert(e, 20, NOW + 10 * MIN); // below: starts the clear timer
    assert.equal(r.next.state, "above");
    assert.equal(r.next.belowSince, NOW + 10 * MIN);
    e = r.next;
    r = stepAlert(e, 40, NOW + 15 * MIN); // back above before clearing: timer resets, no alert
    assert.equal(r.send, false);
    assert.equal(r.next.belowSince, null);
    e = { ...r.next, belowSince: NOW + 20 * MIN };
    assert.equal(stepAlert(e, 20, NOW + 20 * MIN + ALERTS.clearAfterMs - 1).next.state, "above");
    e = stepAlert(e, 20, NOW + 20 * MIN + ALERTS.clearAfterMs).next;
    assert.equal(e.state, "clear");
    // Above again soon after: within the re-alert interval -> nothing; after it -> alert again.
    assert.equal(stepAlert(e, 40, NOW + 60 * MIN).send, false);
    assert.equal(stepAlert(e, 40, NOW + ALERTS.minReAlertMs).send, true);
  });

  it("alert text: safety line in both languages, never the word fire", () => {
    for (const lang of ["en", "es"] as const) {
      for (const e of [entry(), entry({ level: "custom", above: 25 })]) {
        const t = alertText(lang, "ABC123", 41.2, e);
        const all = `${t.title} ${t.body}`;
        assert.match(all, lang === "en" ? /This is not a smoke alarm\. It does not replace official warnings or evacuation orders\./
          : /Esto no es una alarma de humo\. No reemplaza los avisos oficiales ni las órdenes de evacuación\./);
        assert.doesNotMatch(all, /fire|fuego|incendio/i);
        assert.match(all, /ABC123/);
        assert.match(all, /41\.2/);
      }
    }
  });
});

describe("alerts endpoint (emulator)", () => {
  before(() => {
    if (!getApps().length) initializeApp({ projectId: PROJECT });
    db = getFirestore();
  });

  it("validates input", async () => {
    const { code } = await sensor();
    const cases: [string, unknown, string, number][] = [
      ["POST", undefined, "bad_json", 400],
      ["POST", [1, 2], "bad_json", 400],
      ["POST", { code, level: "usg" }, "bad_token", 400],
      ["POST", { token: "nope", code, level: "usg" }, "bad_token", 400],
      ["POST", { token: tok("v"), level: "usg" }, "bad_code", 400],
      ["POST", { token: tok("v"), code: "bad code!", level: "usg" }, "bad_code", 400],
      ["POST", { token: tok("v"), code, level: "good" }, "bad_level", 400],
      ["POST", { token: tok("v"), code, level: "custom" }, "bad_level", 400],
      ["POST", { token: tok("v"), code, level: "custom", ugm3: 9999 }, "bad_level", 400],
      ["POST", { token: tok("v"), code: "ZZZZ99", level: "usg" }, "not_found", 404],
      ["DELETE", { token: tok("v"), code: "x" }, "bad_code", 400],
      ["PUT", { token: tok("v"), code, level: "usg" }, "method_not_allowed", 405],
    ];
    for (const [m, b, err, status] of cases) {
      const r = await call(m, b);
      assert.equal(r.status, status, `${m} ${JSON.stringify(b)} -> ${JSON.stringify(r.body)}`);
      assert.equal(r.body.error, err);
    }
    const big = await handleAlerts(db, { pepper: PEPPER }, { method: "POST", ip: "198.51.100.200",
      rawBody: Buffer.from(JSON.stringify({ token: tok("v"), code, level: "usg", pad: "x".repeat(ALERTS.maxBodyBytes) })) }, NOW);
    assert.equal(big.body.error, "bad_json");
  });

  it("subscribes (token hashed as doc id), keeps state on re-subscribe, resets it on a new level, and keeps a summary", async () => {
    const { id, code } = await sensor();
    const t = tok("sub1");
    let r = await call("POST", { token: t, code: code.toLowerCase(), level: "usg", lang: "es" });
    assert.equal(r.status, 200, JSON.stringify(r.body));
    assert.deepEqual(r.body, { ok: true, code, level: "usg", above: 35.4 });
    assert.ok(!JSON.stringify(r.body).includes(t)); // the token is never echoed
    const ref = db.doc(`alert_subs/${tokenId(t)}`);
    let d = (await ref.get()).data()!;
    assert.equal(d.token, t);
    assert.equal(d.lang, "es");
    assert.deepEqual(d.devices, [id]);
    assert.equal(d.sensors[id].state, "clear");
    assert.equal((d.expireAt as Timestamp).toMillis(), NOW + ALERTS.ttlDays * 86400e3);
    let pub = (await db.doc(`public_sensors/${id}`).get()).data()!;
    assert.equal(pub.alertMin, 35.4);
    assert.equal(pub.alertWatch, false);

    await ref.update(new FieldPath("sensors", id, "state"), "above", new FieldPath("sensors", id, "lastAlertAt"), NOW);
    r = await call("POST", { token: t, code, level: "usg" }, undefined, NOW + 86400e3); // daily re-sync
    d = (await ref.get()).data()!;
    assert.equal(d.sensors[id].state, "above"); // hysteresis state survives a re-subscribe
    assert.equal(d.lang, "en");
    r = await call("POST", { token: t, code, level: "custom", ugm3: 20 });
    d = (await ref.get()).data()!;
    assert.equal(d.sensors[id].state, "clear");
    assert.equal(d.sensors[id].above, 20);
    assert.equal(d.sensors[id].lastAlertAt, NOW); // the re-alert interval still counts
    // A second person with a lower level: summary is the lowest level.
    await call("POST", { token: tok("sub2"), code, level: "moderate" });
    pub = (await db.doc(`public_sensors/${id}`).get()).data()!;
    assert.equal(pub.alertMin, 9.0);
  });

  it("limits sensors per phone", async () => {
    const t = tok("many");
    for (let i = 0; i < ALERTS.maxSensorsPerToken; i++) {
      const { code } = await sensor();
      assert.equal((await call("POST", { token: t, code, level: "usg" })).status, 200);
    }
    const { code } = await sensor();
    const r = await call("POST", { token: t, code, level: "usg" });
    assert.equal(r.body.error, "too_many_sensors");
  });

  it("unsubscribes one sensor, then all; needs the real token; same answer either way", async () => {
    const a = await sensor();
    const b = await sensor();
    const t = tok("unsub");
    await call("POST", { token: t, code: a.code, level: "usg" });
    await call("POST", { token: t, code: b.code, level: "unhealthy" });
    const ref = db.doc(`alert_subs/${tokenId(t)}`);
    assert.equal((await call("DELETE", { token: tok("someone-else"), code: a.code })).status, 200);
    assert.equal(Object.keys((await ref.get()).get("sensors")).length, 2);
    assert.equal((await call("DELETE", { token: t, code: a.code })).status, 200);
    const d = (await ref.get()).data()!;
    assert.deepEqual(d.devices, [b.id]);
    assert.equal(d.token, t); // the rest of the doc is kept
    assert.equal((await db.doc(`public_sensors/${a.id}`).get()).get("alertMin"), null);
    assert.equal((await call("DELETE", { token: t })).status, 200);
    assert.equal((await ref.get()).exists, false);
    assert.equal((await db.doc(`public_sensors/${b.id}`).get()).get("alertMin"), null);
  });

  it("rate-limits per IP", async () => {
    const ip = "203.0.113.99";
    let last = 0;
    for (let i = 0; i <= ALERTS.perIpPerHour; i++) last = (await call("DELETE", { token: tok("rl") }, ip)).status;
    assert.equal(last, 429);
    assert.equal((await call("DELETE", { token: tok("rl") }, "203.0.113.98")).status, 200); // other addresses unaffected
    assert.equal((await call("DELETE", { token: tok("rl") }, ip, NOW + 3600e3)).status, 200); // next hour
  });

  it("'Delete my data' removes alert subscriptions to that sensor", async () => {
    const a = await sensor();
    const b = await sensor();
    await db.doc(`devices/${a.id}`).set({ status: "active" });
    await call("POST", { token: tok("del1"), code: a.code, level: "usg" });
    await call("POST", { token: tok("del2"), code: a.code, level: "usg" });
    await call("POST", { token: tok("del2"), code: b.code, level: "usg" });
    await deleteSensorData(db, a.id, NOW);
    assert.equal((await db.doc(`alert_subs/${tokenId(tok("del1"))}`).get()).exists, false);
    const d2 = (await db.doc(`alert_subs/${tokenId(tok("del2"))}`).get()).data()!;
    assert.deepEqual(d2.devices, [b.id]);
    assert.equal(d2.token, tok("del2"));
  });
});

describe("alert evaluation in the publish job (emulator)", () => {
  const nws: Fetcher = async () => ({ ok: false, json: async () => ({}) });
  const deps = (send?: (m: AlertMessage[]) => Promise<SendResult[]>) => ({
    geocode: async () => ({ kind: "unavailable" as const }), nws, alerts: send,
  });
  const state = async (t: string, id: string) => (await db.doc(`alert_subs/${tokenId(t)}`).get()).get("sensors")?.[id] as SubEntry;

  it("alerts once above the level, not again while above, clears only after staying below, then re-alerts after the interval", async () => {
    const { id, code } = await sensor();
    const t = tok("eval1");
    await call("POST", { token: t, code, level: "usg", lang: "en" });
    const f = fakeSender();
    let now = NOW;
    await reading(id, rawFor(20), now - MIN); // below: no reads of subs needed, nothing sent
    await runPublish(db, deps(f.send), now);
    assert.equal(f.sent.length, 0);

    now += 5 * MIN;
    await reading(id, rawFor(42), now - MIN);
    await runPublish(db, deps(f.send), now);
    assert.equal(f.sent.length, 1);
    assert.equal(f.sent[0].token, t);
    assert.match(f.sent[0].body, new RegExp(`PM2\\.5 is ${corrected(rawFor(42)).toFixed(1)}`));
    assert.match(f.sent[0].body, /not a smoke alarm/);
    assert.equal(f.sent[0].data.code, code);
    assert.equal((await state(t, id)).state, "above");
    assert.equal((await db.doc(`public_sensors/${id}`).get()).get("alertWatch"), true);

    now += 5 * MIN;
    await reading(id, rawFor(60), now - MIN);
    await runPublish(db, deps(f.send), now);
    assert.equal(f.sent.length, 1); // still above: no repeat

    now += 5 * MIN;
    await reading(id, rawFor(15), now - MIN);
    await runPublish(db, deps(f.send), now);
    let s = await state(t, id);
    assert.equal(s.state, "above"); // below, but not for long enough
    assert.equal(s.belowSince, now);

    now += ALERTS.clearAfterMs;
    await reading(id, rawFor(15), now - MIN);
    await runPublish(db, deps(f.send), now);
    s = await state(t, id);
    assert.equal(s.state, "clear");
    assert.equal((await db.doc(`public_sensors/${id}`).get()).get("alertWatch"), false);

    now += 5 * MIN; // above again, inside the re-alert interval
    await reading(id, rawFor(45), now - MIN);
    await runPublish(db, deps(f.send), now);
    assert.equal(f.sent.length, 1);

    now = NOW + 5 * MIN + ALERTS.minReAlertMs; // interval over, still above
    await reading(id, rawFor(45), now - MIN);
    await runPublish(db, deps(f.send), now);
    assert.equal(f.sent.length, 2);
  });

  it("never alerts on offline or stale sensors", async () => {
    const off = await sensor();
    const stale = await sensor();
    await call("POST", { token: tok("stale"), code: off.code, level: "moderate" });
    await call("POST", { token: tok("stale"), code: stale.code, level: "moderate" });
    // Offline: last upload 2 h ago. Stale: uploads arrive (online), but the newest reading is 45 min old.
    await reading(off.id, 400, NOW - 2 * 3600e3);
    await db.doc(`readings_hourly/${stale.id}_${hourKeyUtc(NOW)}`).set({
      deviceId: stale.id, lastSeen: Timestamp.fromMillis(NOW - MIN), latest: { ts: Math.floor((NOW - 45 * MIN) / 1000), pm25: 400 }, r: {},
    });
    const f = fakeSender();
    await runPublish(db, deps(f.send), NOW);
    assert.equal(f.sent.filter((m) => m.token === tok("stale")).length, 0);
    assert.equal((await state(tok("stale"), off.id)).state, "clear");
  });

  it("drops tokens FCM reports as invalid; keeps others for a retry on a temporary error", async () => {
    const { id, code } = await sensor();
    const bad = tok("gone");
    const flaky = tok("flaky");
    const good = tok("good");
    for (const t of [bad, flaky, good]) await call("POST", { token: t, code, level: "usg" });
    await reading(id, rawFor(50), NOW - MIN);
    const f = fakeSender((m) => (m.token === bad ? "invalid" : m.token === flaky ? "error" : "ok"));
    await runPublish(db, deps(f.send), NOW);
    assert.equal((await db.doc(`alert_subs/${tokenId(bad)}`).get()).exists, false);
    assert.equal((await state(flaky, id)).state, "clear"); // not marked sent -> retried next run
    assert.equal((await state(good, id)).state, "above");
    await reading(id, rawFor(50), NOW + 4 * MIN);
    const f2 = fakeSender();
    await runPublish(db, deps(f2.send), NOW + 5 * MIN);
    assert.deepEqual(f2.sent.map((m) => m.token), [flaky]);
  });

  it("with push not set up, nothing is sent and nothing is marked sent", async () => {
    const { id, code } = await sensor();
    await call("POST", { token: tok("nopush"), code, level: "usg" });
    await reading(id, rawFor(50), NOW - MIN);
    await runPublish(db, deps(undefined), NOW);
    assert.equal((await state(tok("nopush"), id)).state, "clear");
  });

  it("snapshot never exposes alert fields", async () => {
    const { code } = await sensor({ alertMin: 9, alertWatch: true });
    const snap = await runPublish(db, deps(fakeSender().send), NOW);
    const e = snap.sensors.find((s) => s.code === code)!;
    assert.ok(e);
    assert.ok(!("alertMin" in e) && !("alertWatch" in e));
    assert.ok(!JSON.stringify(snap).includes("fcm_"));
  });
});

describe("Madavi proxy (fake fetch only)", () => {
  const frames = (ts: number[], p2: number[], p1?: number[], p0?: number[]) => ({
    results: { A: { status: 200, frames: [
      ...(p0 ? [{ schema: { name: "sensors.PMS_P0" }, data: { values: [ts, p0] } }] : []),
      ...(p1 ? [{ schema: { name: "sensors.PMS_P1" }, data: { values: [ts, p1] } }] : []),
      { schema: { name: "sensors.PMS_P2" }, data: { values: [ts, p2] } },
    ] } },
  });
  const fake = (body: unknown, ok = true, status = 200) => {
    const calls: { url: string; body: string }[] = [];
    const f: MadaviFetch = async (url, init) => {
      calls.push({ url, body: init.body });
      return { ok, status, json: async () => body };
    };
    return { calls, f };
  };
  beforeEach(() => clearMadaviCache());

  it("rejects bad chip IDs without calling Madavi (no query injection)", async () => {
    const { calls, f } = fake({});
    for (const id of ["", "esp8266-", "esp8266-12a", "esp8266-1' OR 1=1 --", "esp32-123", "esp8266-12345678901"]) {
      const r = await handleMadavi(id, f, NOW);
      assert.equal(r.status, 400, id);
    }
    assert.equal(calls.length, 0);
    assert.throws(() => madaviQuery("esp8266-1' OR '1'='1"));
  });

  it("returns the newest raw values and a PM2.5 series, labelled unofficial/raw, CDN-cached ~3 min", async () => {
    const t0 = NOW - 10 * MIN;
    const { calls, f } = fake(frames([t0 + 300e3, t0], [32.3, 29.9], [35.4, 32.2], [19.1, 17.1]));
    const r = await handleMadavi("esp8266-11001626", f, NOW);
    assert.equal(r.status, 200);
    assert.match(r.cache, /s-maxage=180/);
    assert.equal(r.body.unofficial, true);
    assert.equal(r.body.raw, true);
    assert.match(String(r.body.note), /Unofficial raw readings.*Not corrected/);
    assert.equal(r.body.sensor, "PMS");
    assert.deepEqual(r.body.latest, { ts: Math.floor((t0 + 300e3) / 1000), pm25: 32.3, pm10: 35.4, pm1: 19.1 });
    assert.deepEqual(r.body.points, [[Math.floor(t0 / 1000), 29.9], [Math.floor((t0 + 300e3) / 1000), 32.3]]);
    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "https://api-rrd.madavi.de:3000/grafana/api/ds/query");
    const q = JSON.parse(calls[0].body);
    assert.equal(q.queries[0].datasource.uid, "zVHIU1WMz");
    assert.match(q.queries[0].query, /"node" = 'esp8266-11001626'/);
    // Second request within 3 min: served from the instance cache, Madavi not called again.
    await handleMadavi("esp8266-11001626", f, NOW + 2 * MIN);
    assert.equal(calls.length, 1);
    await handleMadavi("esp8266-11001626", f, NOW + 4 * MIN);
    assert.equal(calls.length, 2);
  });

  it("falls back to SDS011 fields, and reports no recent data", async () => {
    const sds = { results: { A: { frames: [{ schema: { name: "sensors.SDS_P2" }, data: { values: [[NOW], [7.5]] } }] } } };
    assert.equal(parseFrames(sds).sensor, "SDS");
    assert.equal(parseFrames(sds).latest!.pm25, 7.5);
    const r = await handleMadavi("esp8266-42", fake({ results: { A: { status: 200, frames: [] } } }).f, NOW);
    assert.equal(r.status, 404);
    assert.equal(r.body.error, "no_recent_data");
    assert.equal(parseFrames(null).latest, null);
    assert.equal(parseFrames({ results: { A: { frames: [{ schema: { name: "sensors.PMS_P2" }, data: { values: [[NOW], ["x"]] } }] } } }).latest, null);
  });

  it("Madavi errors and timeouts give a short-cached 502", async () => {
    let r = await handleMadavi("esp8266-7", fake({}, false, 500).f, NOW);
    assert.equal(r.status, 502);
    assert.match(r.cache, /s-maxage=60/);
    clearMadaviCache();
    const hang: MadaviFetch = (_u, init) => new Promise((_, rej) => init.signal.addEventListener("abort", () => rej(new Error("timeout"))));
    const started = Date.now();
    r = await handleMadavi("esp8266-8", hang, NOW);
    assert.equal(r.status, 502);
    assert.ok(Date.now() - started < 7000);
  });
});
