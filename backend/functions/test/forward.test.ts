// Sensor.Community forwarding (M8) and Madavi (founder decision 2026-11-30).
import { strict as assert } from "node:assert";
import { randomBytes } from "node:crypto";

import { getApps, initializeApp } from "firebase-admin/app";
import { Firestore, getFirestore } from "firebase-admin/firestore";

import {
  forwardMadavi, forwardOne, forwardTask, MADAVI_URL, madaviRequest, parseMadaviSetting, RetryableError, SC_URL, ScTask,
  scRequest, taskFor,
} from "../src/forward";
import { clearRegistryCache, handleIngest } from "../src/ingest";
import { sign } from "../src/lib/hmac";
import { Reading } from "../src/lib/payload";

const NOW_S = 1795400000;
const reading = (ts: number, extra: Partial<Reading> = {}): Reading => ({
  ts, n: 60, pm1_cf1: 9, pm25_cf1: 14, pm10_cf1: 20, pm1_atm: 6.04, pm25_atm: 9.456, pm10_atm: 12, counts: [1, 1, 1, 1, 1, 1],
  pm25_cf1_min: 10, pm25_cf1_max: 18, temp_c: null, rh: null, ...extra,
});

describe("Sensor.Community payload (unit)", () => {
  it("matches the push API: headers, string values, P0/P1/P2 from the ATM fields, no timestamp, no location", () => {
    const t = taskFor("esp8266-11001626", "0.6.0", [reading(NOW_S - 30)], NOW_S)!;
    const r = scRequest(t);
    assert.equal(r.url, "https://api.sensor.community/v1/push-sensor-data/");
    assert.equal(r.url, SC_URL);
    assert.equal(r.headers["X-Sensor"], "esp8266-11001626");
    assert.equal(r.headers["X-Pin"], "1");
    assert.equal(r.headers["Content-Type"], "application/json");
    assert.deepEqual(JSON.parse(r.body), {
      software_version: "ProseFire-0.6.0",
      sensordatavalues: [{ value_type: "P0", value: "6.04" }, { value_type: "P1", value: "12.00" }, { value_type: "P2", value: "9.46" }],
    });
    assert.equal(/timestamp|"ts"|lat|lng|address|zip/i.test(r.body), false);
  });
  it("sends only the newest fresh reading (Sensor.Community stamps arrival time)", () => {
    assert.equal(taskFor("esp8266-1", "x", [reading(NOW_S - 400)], NOW_S), null); // 6.7 min old
    assert.equal(taskFor("esp8266-1", "x", [], NOW_S), null);
    assert.equal(taskFor("esp8266-1", "x", [reading(NOW_S - 10, { n: 0 })], NOW_S), null);
    assert.equal(taskFor("esp8266-1", "x", [reading(NOW_S - 900), reading(NOW_S - 20, { pm25_atm: 33 })], NOW_S)!.pm25, 33);
  });
  it("retries only on 5xx/429; network errors/timeouts aren't retried (no duplicates); late retries are dropped", async () => {
    const t: ScTask = { deviceId: "esp8266-1", fw: "x", pm1: 1, pm25: 2, pm10: 3, ts: NOW_S };
    assert.equal(await forwardOne(t, async () => ({ status: 201 }), NOW_S), "sent");
    await assert.rejects(forwardOne(t, async () => ({ status: 503 }), NOW_S), RetryableError);
    await assert.rejects(forwardOne(t, async () => ({ status: 429 }), NOW_S), RetryableError);
    assert.equal(await forwardOne(t, async () => { throw new Error("ECONNRESET"); }, NOW_S), "lost");
    assert.equal(await forwardOne(t, async () => ({ status: 403 }), NOW_S), "rejected");
    assert.equal(await forwardOne(t, async () => ({ status: 201 }), NOW_S + 301), "stale"); // > 5 min: would be mis-timed
  });
});

describe("Madavi payload and setting (unit)", () => {
  it("matches airrohr's Madavi upload: HTTPS, X-Sensor, no X-Pin/MAC, PMS_ prefixed names, no timestamp or location", () => {
    const t = taskFor("esp8266-11001626", "0.7.6", [reading(NOW_S - 30)], NOW_S)!;
    const r = madaviRequest(t);
    assert.equal(r.url, "https://api-rrd.madavi.de/data.php");
    assert.equal(r.url, MADAVI_URL);
    assert.equal(r.headers["X-Sensor"], "esp8266-11001626");
    assert.equal(r.headers["Content-Type"], "application/json");
    assert.equal(r.headers["User-Agent"], "ProseFire/0.7.6");
    assert.deepEqual(Object.keys(r.headers).sort(), ["Content-Type", "User-Agent", "X-Sensor"]); // no X-Pin, no X-MAC-ID
    assert.deepEqual(JSON.parse(r.body), {
      software_version: "ProseFire-0.7.6",
      sensordatavalues: [
        { value_type: "PMS_P0", value: "6.04" }, { value_type: "PMS_P1", value: "12.00" }, { value_type: "PMS_P2", value: "9.46" },
      ],
    });
    assert.equal(/timestamp|"ts"|lat|lng|address|zip|signal|mac/i.test(r.body), false);
  });
  it("MADAVI_FORWARD: empty = off, 'all' = every outdoor sensor, else a list of valid device IDs", () => {
    assert.deepEqual(parseMadaviSetting(""), { all: false, devices: new Set() });
    assert.deepEqual(parseMadaviSetting(undefined), { all: false, devices: new Set() });
    assert.deepEqual(parseMadaviSetting(" all "), { all: true, devices: new Set() });
    assert.deepEqual(parseMadaviSetting("esp8266-11001626, esp8266-1,oops,esp32-5,esp32-x,"),
      { all: false, devices: new Set(["esp8266-11001626", "esp8266-1", "esp32-5"]) });
    assert.equal(parseMadaviSetting("ALL").all, false); // only the exact word turns it on for everyone
  });
  it("Madavi is one try with its own 5 s timeout, never throws, and drops stale readings", async () => {
    const t: ScTask = { deviceId: "esp8266-1", fw: "x", pm1: 1, pm25: 2, pm10: 3, ts: NOW_S };
    let timeout: number | undefined;
    await forwardMadavi(t, async (_u, _h, _b, ms) => { timeout = ms; return { status: 200 }; }, NOW_S);
    assert.equal(timeout, 5000);
    assert.equal(await forwardMadavi(t, async () => ({ status: 307 }), NOW_S), "rejected"); // redirects aren't followed
    assert.equal(await forwardMadavi(t, async () => ({ status: 200 }), NOW_S), "sent");
    assert.equal(await forwardMadavi(t, async () => ({ status: 503 }), NOW_S), "rejected"); // not retried
    assert.equal(await forwardMadavi(t, async () => { throw new Error("ETIMEDOUT"); }, NOW_S), "lost");
    assert.equal(await forwardMadavi(t, async () => ({ status: 200 }), NOW_S + 301), "stale");
  });
  it("one task sends to each destination; a Sensor.Community retry never resends Madavi", async () => {
    const base: ScTask = { deviceId: "esp8266-1", fw: "x", pm1: 1, pm25: 2, pm10: 3, ts: NOW_S };
    const calls: string[] = [];
    const post = (sc: number, md: number) => async (url: string) => {
      calls.push(url === SC_URL ? "sc" : url === MADAVI_URL ? "madavi" : url);
      return { status: url === SC_URL ? sc : md };
    };
    await forwardTask({ ...base }, 0, post(201, 200), NOW_S); // old task without dests = Sensor.Community only
    assert.deepEqual(calls, ["sc"]);
    calls.length = 0;
    await forwardTask({ ...base, dests: ["madavi"] }, 0, post(201, 200), NOW_S);
    assert.deepEqual(calls, ["madavi"]);
    calls.length = 0;
    await assert.rejects(forwardTask({ ...base, dests: ["sc", "madavi"] }, 0, post(503, 200), NOW_S), RetryableError);
    assert.deepEqual(calls.sort(), ["madavi", "sc"]); // Madavi still went out on the first try
    calls.length = 0;
    await forwardTask({ ...base, dests: ["sc", "madavi"] }, 1, post(201, 200), NOW_S); // the retry
    assert.deepEqual(calls, ["sc"]);
    calls.length = 0;
    await forwardTask({ ...base, dests: ["madavi"] }, 0, post(201, 500), NOW_S); // Madavi failing never throws
    assert.deepEqual(calls, ["madavi"]);
  });
});

describe("forwarding gate in ingest (emulator)", () => {
  let db: Firestore;
  before(() => {
    if (!getApps().length) initializeApp({ projectId: process.env.GCLOUD_PROJECT ?? "demo-prosefire" });
    db = getFirestore();
  });

  type SetupInfo = { address: string; zip: string; indoor: boolean };
  async function upload(id: string, secret: string, enroll: boolean, deps: Parameters<typeof handleIngest>[3],
    opts: { setup?: SetupInfo; readingTs?: number } = {}) {
    const body = Buffer.from(JSON.stringify({
      fw: "0.6.0", uptime_s: 5, rssi: -50, readings: [reading(opts.readingTs ?? NOW_S - 30)], ...(opts.setup ? { setup: opts.setup } : {}),
    }));
    const ts = String(NOW_S);
    const headers: Record<string, string> = { "x-device-id": id, "x-timestamp": ts, "x-signature": sign(secret, ts, body) };
    if (enroll) headers["x-enroll-secret"] = secret;
    return handleIngest(db, { method: "POST", headers, rawBody: body }, NOW_S * 1000, deps);
  }

  it("enqueues only when the flag is on AND the sensor is registered at Sensor.Community", async () => {
    const tasks: ScTask[] = [];
    const enqueueForward = async (t: ScTask) => void tasks.push(t);
    const a = `esp8266-${880000 + Math.floor(Math.random() * 9999)}`;
    const b = `esp8266-${890000 + Math.floor(Math.random() * 9999)}`;
    await db.doc(`devices/${a}`).set({ status: "allowlisted" });
    await db.doc(`devices/${b}`).set({ status: "allowlisted", scRegistered: true, indoor: false });
    const sa = randomBytes(32).toString("hex"), sb = randomBytes(32).toString("hex");
    clearRegistryCache();
    assert.equal((await upload(b, sb, true, { scEnabled: false, enqueueForward })).status, 200); // flag OFF (default)
    assert.equal(tasks.length, 0);
    assert.equal((await upload(a, sa, true, { scEnabled: true, enqueueForward })).status, 200); // not registered
    assert.equal(tasks.length, 0);
    clearRegistryCache();
    const r = await upload(b, sb, false, { scEnabled: true, enqueueForward });
    assert.equal(r.status, 200);
    assert.equal(r.body.duplicates, 1); // same reading again -> not accepted -> not forwarded twice
    assert.equal(tasks.length, 0);
  });

  it("forwards a newly accepted fresh reading, and a failing queue never fails the upload", async () => {
    const id = `esp8266-${900000 + Math.floor(Math.random() * 9999)}`;
    await db.doc(`devices/${id}`).set({ status: "allowlisted", scRegistered: true, indoor: false });
    const secret = randomBytes(32).toString("hex");
    const tasks: ScTask[] = [];
    clearRegistryCache();
    const ok = await upload(id, secret, true, { scEnabled: true, enqueueForward: async (t) => void tasks.push(t) });
    assert.equal(ok.status, 200);
    assert.equal(tasks.length, 1);
    assert.equal(tasks[0].deviceId, id);
    assert.equal(tasks[0].pm25, 9.456);
    assert.deepEqual(tasks[0].dests, ["sc"]);
    const id2 = `esp8266-${910000 + Math.floor(Math.random() * 9999)}`;
    await db.doc(`devices/${id2}`).set({ status: "allowlisted", scRegistered: true, indoor: false });
    const s2 = randomBytes(32).toString("hex");
    const r = await upload(id2, s2, true, { scEnabled: true, enqueueForward: async () => { throw new Error("queue down"); } });
    assert.equal(r.status, 200);
  });

  it("never forwards indoor sensors (founder decision)", async () => {
    const id = `esp8266-${930000 + Math.floor(Math.random() * 9999)}`;
    await db.doc(`devices/${id}`).set({ status: "allowlisted", scRegistered: true, indoor: true });
    const tasks: ScTask[] = [];
    clearRegistryCache();
    const r = await upload(id, randomBytes(32).toString("hex"), true, { scEnabled: true, enqueueForward: async (t) => void tasks.push(t) });
    assert.equal(r.status, 200);
    assert.equal(tasks.length, 0);
  });

  it("Madavi: a listed test sensor is sent even when inside, without Sensor.Community registration", async () => {
    const id = `esp8266-${940000 + Math.floor(Math.random() * 9999)}`;
    const other = `esp8266-${950000 + Math.floor(Math.random() * 9999)}`;
    await db.doc(`devices/${id}`).set({ status: "allowlisted", indoor: true });
    await db.doc(`devices/${other}`).set({ status: "allowlisted" });
    const tasks: ScTask[] = [];
    const enqueueForward = async (t: ScTask) => void tasks.push(t);
    const madavi = parseMadaviSetting(id);
    clearRegistryCache();
    assert.equal((await upload(id, randomBytes(32).toString("hex"), true, { scEnabled: false, madavi, enqueueForward })).status, 200);
    assert.equal(tasks.length, 1);
    assert.deepEqual(tasks[0].dests, ["madavi"]);
    assert.equal((await upload(other, randomBytes(32).toString("hex"), true, { scEnabled: false, madavi, enqueueForward })).status, 200);
    assert.equal(tasks.length, 1); // not listed -> not sent
  });

  it("Madavi 'all': outdoor sensors only; with Sensor.Community on too, one task carries both", async () => {
    const out = `esp8266-${960000 + Math.floor(Math.random() * 9999)}`;
    const inside = `esp8266-${970000 + Math.floor(Math.random() * 9999)}`;
    await db.doc(`devices/${out}`).set({ status: "allowlisted", scRegistered: true, indoor: false });
    await db.doc(`devices/${inside}`).set({ status: "allowlisted", scRegistered: true, indoor: true });
    const tasks: ScTask[] = [];
    const enqueueForward = async (t: ScTask) => void tasks.push(t);
    const madavi = parseMadaviSetting("all");
    clearRegistryCache();
    assert.equal((await upload(out, randomBytes(32).toString("hex"), true, { scEnabled: true, madavi, enqueueForward })).status, 200);
    assert.equal((await upload(inside, randomBytes(32).toString("hex"), true, { scEnabled: true, madavi, enqueueForward })).status, 200);
    assert.equal(tasks.length, 1);
    assert.equal(tasks[0].deviceId, out);
    assert.deepEqual(tasks[0].dests, ["sc", "madavi"]);
  });

  it("'all' and Sensor.Community need a chosen Outside: 'not chosen yet' (computer setup before the claim) isn't sent", async () => {
    const id = `esp8266-${980000 + Math.floor(Math.random() * 9999)}`;
    await db.doc(`devices/${id}`).set({ status: "allowlisted", scRegistered: true }); // no indoor field yet
    const tasks: ScTask[] = [];
    clearRegistryCache();
    const r = await upload(id, randomBytes(32).toString("hex"), true,
      { scEnabled: true, madavi: parseMadaviSetting("all"), enqueueForward: async (t) => void tasks.push(t) });
    assert.equal(r.status, 200);
    assert.equal(tasks.length, 0);
  });

  it("a setup choice in an upload updates the cache at once (no outdoor sends right after choosing Inside)", async () => {
    const id = `esp8266-${990000 + Math.floor(Math.random() * 9999)}`;
    await db.doc(`devices/${id}`).set({ status: "allowlisted", indoor: false }); // was outside before (e.g. a re-setup)
    const secret = randomBytes(32).toString("hex");
    const tasks: ScTask[] = [];
    const deps = { scEnabled: false, madavi: parseMadaviSetting("all"), enqueueForward: async (t: ScTask) => void tasks.push(t) };
    const setup = (indoor: boolean) => ({ address: "1 Test St", zip: "12345", indoor });
    clearRegistryCache();
    // enrolling upload carries "Inside": not sent, and the cached entry must say inside too
    assert.equal((await upload(id, secret, true, deps, { setup: setup(true), readingTs: NOW_S - 60 })).status, 200);
    assert.equal((await upload(id, secret, false, deps, { readingTs: NOW_S - 50 })).status, 200);
    assert.equal(tasks.length, 0);
    // re-setup to Outside on an enrolled sensor: this upload and the next are sent
    assert.equal((await upload(id, secret, false, deps, { setup: setup(false), readingTs: NOW_S - 40 })).status, 200);
    assert.equal((await upload(id, secret, false, deps, { readingTs: NOW_S - 30 })).status, 200);
    assert.equal(tasks.length, 2);
    // and back to Inside: nothing more
    assert.equal((await upload(id, secret, false, deps, { setup: setup(true), readingTs: NOW_S - 20 })).status, 200);
    assert.equal((await upload(id, secret, false, deps, { readingTs: NOW_S - 10 })).status, 200);
    assert.equal(tasks.length, 2);
  });

  it("a hanging queue call can't hold the upload (2 s limit)", async () => {
    const id = `esp8266-${920000 + Math.floor(Math.random() * 9999)}`;
    await db.doc(`devices/${id}`).set({ status: "allowlisted", scRegistered: true });
    clearRegistryCache();
    const started = Date.now();
    const r = await upload(id, randomBytes(32).toString("hex"), true, { scEnabled: true, enqueueForward: () => new Promise<void>(() => undefined) });
    assert.equal(r.status, 200);
    assert.ok(Date.now() - started < 5000, `took ${Date.now() - started} ms`);
  });
});
