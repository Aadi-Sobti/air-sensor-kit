// Claim flow against the Firestore emulator: device uploads sha256(t) -> browser claims with t.
import { strict as assert } from "node:assert";
import { randomBytes } from "node:crypto";

import { getApps, initializeApp } from "firebase-admin/app";
import { Firestore, getFirestore } from "firebase-admin/firestore";

import { logger } from "firebase-functions";

import { CLAIM, handleClaim } from "../src/claim";
import { aqiFromPm25 } from "../src/lib/aqi";
import { epaCorrect } from "../src/lib/correction";
import { clearRegistryCache, handleIngest } from "../src/ingest";
import { Geocoder } from "../src/lib/geocode";
import { sha256Hex, sign } from "../src/lib/hmac";

const PROJECT = process.env.GCLOUD_PROJECT ?? "demo-prosefire";
const NOW = Date.UTC(2026, 10, 21, 16, 10, 0);
const NOW_S = Math.floor(NOW / 1000);
let db: Firestore;
let n = 0;

const match: Geocoder = async () => ({ kind: "match", point: { lat: 40.8075, lng: -73.9626, matchedAddress: "MATCHED" } });
const noMatch: Geocoder = async () => ({ kind: "no_match" });
const down: Geocoder = async () => ({ kind: "unavailable" });

async function uploadedDevice(withClaim = true): Promise<{ id: string; token: string }> {
  const id = `esp8266-${7000000 + ++n}${Math.floor(Math.random() * 1000)}`;
  await db.doc(`devices/${id}`).set({ status: "allowlisted" });
  const secret = randomBytes(32).toString("hex");
  const token = randomBytes(16).toString("hex");
  const body = JSON.stringify({
    fw: "0.4.0", uptime_s: 50, rssi: -40,
    readings: [{ ts: NOW_S - 5, n: 12, pm1_cf1: 3, pm25_cf1: 7.5, pm10_cf1: 9, pm1_atm: 3, pm25_atm: 7.5, pm10_atm: 9,
                 counts: [900, 300, 50, 5, 1, 0], pm25_cf1_min: 6, pm25_cf1_max: 9 }],
    ...(withClaim ? { claim_token_hash: sha256Hex(token) } : {}),
  });
  const ts = String(NOW_S);
  const r = await handleIngest(db, { method: "POST", rawBody: Buffer.from(body), headers: {
    "x-device-id": id, "x-timestamp": ts, "x-signature": sign(secret, ts, Buffer.from(body)), "x-enroll-secret": secret,
  } }, NOW);
  assert.equal(r.status, 200);
  return { id, token };
}

const claimBody = (d: string, t: string, extra: Record<string, unknown> = {}) =>
  Buffer.from(JSON.stringify({ d, t, address: "123 Example St, Apt 4", zip: "10027", indoor: false, ...extra }));

describe("claim (emulator)", () => {
  before(() => {
    if (!getApps().length) initializeApp({ projectId: PROJECT });
    db = getFirestore();
  });
  beforeEach(() => clearRegistryCache());

  it("claims with the right token, geocodes privately, returns the first reading", async () => {
    const { id, token } = await uploadedDevice();
    const r = await handleClaim(db, "POST", claimBody(id, token), NOW + 30e3, match);
    assert.equal(r.status, 200, JSON.stringify(r.body));
    assert.equal(r.body.located, true);
    const latest = r.body.latest as { pm25: number; aqi: number; cat: string };
    assert.equal(latest.pm25, Math.round(epaCorrect(7.5, 50) * 10) / 10); // EPA-corrected, not raw
    assert.equal(latest.aqi, aqiFromPm25(latest.pm25));
    assert.match(String(r.body.code), /^[A-Z2-9]{6}$/);
    const loc = (await db.doc(`private_locations/${id}`).get()).data()!;
    assert.equal(loc.lat, 40.8075);
    assert.equal(loc.address, "123 Example St, Apt 4");
    const dev = (await db.doc(`devices/${id}`).get()).data()!;
    assert.equal(dev.claimTokenHash, undefined);
    assert.equal(dev.indoor, false);
    assert.equal(dev.publicCellPending, true);
  });

  it("privacy: the response and device doc never contain the address or coordinates", async () => {
    const { id, token } = await uploadedDevice();
    const r = await handleClaim(db, "POST", claimBody(id, token), NOW + 30e3, match);
    const s = JSON.stringify(r.body) + JSON.stringify((await db.doc(`devices/${id}`).get()).data());
    assert.equal(/Example|10027|40\.8|73\.9|MATCHED|"(address|matchedAddress|lat|lng|zip)"/i.test(s), false, s);
  });

  it("is single-use: a second claim with the same link fails", async () => {
    const { id, token } = await uploadedDevice();
    assert.equal((await handleClaim(db, "POST", claimBody(id, token), NOW + 30e3, match)).status, 200);
    const again = await handleClaim(db, "POST", claimBody(id, token, { address: "1 Other St" }), NOW + 60e3, match);
    assert.equal(again.status, 409);
    assert.equal((await db.doc(`private_locations/${id}`).get()).get("address"), "123 Example St, Apt 4");
  });

  it("says not_yet before the sensor has uploaded (the page keeps polling)", async () => {
    const id = `esp8266-${8000000 + ++n}`;
    await db.doc(`devices/${id}`).set({ status: "allowlisted" });
    const r = await handleClaim(db, "POST", claimBody(id, randomBytes(16).toString("hex")), NOW, match);
    assert.equal(r.status, 409);
    assert.equal(r.body.error, "not_ready");
    const { id: id2 } = await uploadedDevice(false); // enrolled but no claim hash yet
    assert.equal((await handleClaim(db, "POST", claimBody(id2, randomBytes(16).toString("hex")), NOW, match)).body.error, "not_ready");
  });

  it("gives one identical answer for unknown device, no claim yet, wrong token, and used token", async () => {
    const tok = () => randomBytes(16).toString("hex");
    const unknown = await handleClaim(db, "POST", claimBody("esp8266-999999999", tok()), NOW, match);
    const { id: pendingId } = await uploadedDevice(false);
    const noClaim = await handleClaim(db, "POST", claimBody(pendingId, tok()), NOW, match);
    const { id } = await uploadedDevice();
    const wrong = await handleClaim(db, "POST", claimBody(id, tok()), NOW + 1e3, match);
    const used = await uploadedDevice();
    await handleClaim(db, "POST", claimBody(used.id, used.token), NOW + 1e3, match);
    const again = await handleClaim(db, "POST", claimBody(used.id, used.token), NOW + 2e3, match);
    for (const r of [unknown, noClaim, wrong, again]) assert.deepEqual([r.status, r.body], [409, { ok: false, error: "not_ready" }]);
    assert.equal((await db.doc(`private_locations/${id}`).get()).exists, false);
  });

  it("normal polling (25 tries over 2 min before the sensor uploads) never trips the limit", async () => {
    const id = `esp8266-${8500000 + ++n}`;
    await db.doc(`devices/${id}`).set({ status: "allowlisted" });
    const token = randomBytes(16).toString("hex");
    for (let i = 0; i < 25; i++) {
      assert.equal((await handleClaim(db, "POST", claimBody(id, token), NOW + i * 5e3, match)).status, 409);
    }
    // now the sensor enrolls and uploads this token's hash
    const secret = randomBytes(32).toString("hex");
    const body = JSON.stringify({ fw: "0.4.0", uptime_s: 1, rssi: -40, readings: [], claim_token_hash: sha256Hex(token) });
    const ts = String(NOW_S + 125);
    const up = await handleIngest(db, { method: "POST", rawBody: Buffer.from(body), headers: {
      "x-device-id": id, "x-timestamp": ts, "x-signature": sign(secret, ts, Buffer.from(body)), "x-enroll-secret": secret,
    } }, NOW + 125e3);
    assert.equal(up.status, 200, JSON.stringify(up.body)); // health-only upload carrying the claim
    const r = await handleClaim(db, "POST", claimBody(id, token), NOW + 130e3, match);
    assert.equal(r.status, 200, JSON.stringify(r.body));
    assert.equal(r.body.latest, null); // no reading yet: the page says it will show up soon
  });

  it("a used token can't be revived by the sensor re-sending the same hash (lost 200 + retry)", async () => {
    const id = `esp8266-${8600000 + ++n}`;
    await db.doc(`devices/${id}`).set({ status: "allowlisted" });
    const secret = randomBytes(32).toString("hex");
    const token = randomBytes(16).toString("hex");
    const send = async (atMs: number, enroll: boolean) => {
      const body = JSON.stringify({ fw: "0.4.0", uptime_s: 1, rssi: -40, readings: [], claim_token_hash: sha256Hex(token) });
      const ts = String(Math.floor(atMs / 1000));
      const headers: Record<string, string> = { "x-device-id": id, "x-timestamp": ts, "x-signature": sign(secret, ts, Buffer.from(body)) };
      if (enroll) headers["x-enroll-secret"] = secret;
      return handleIngest(db, { method: "POST", rawBody: Buffer.from(body), headers }, atMs);
    };
    assert.equal((await send(NOW, true)).status, 200);
    assert.equal((await handleClaim(db, "POST", claimBody(id, token), NOW + 5e3, match)).status, 200);
    clearRegistryCache();
    assert.equal((await send(NOW + 20e3, false)).status, 200); // retry of the same upload
    const r = await handleClaim(db, "POST", claimBody(id, token, { address: "9 Attacker Ave" }), NOW + 30e3, match);
    assert.equal(r.status, 409);
    assert.equal((await db.doc(`private_locations/${id}`).get()).get("address"), "123 Example St, Apt 4");
  });

  it("logs never contain the address, ZIP, token, or coordinates", async () => {
    const lines: string[] = [];
    const orig = { info: logger.info, warn: logger.warn };
    logger.info = (...a: unknown[]) => void lines.push(JSON.stringify(a));
    logger.warn = (...a: unknown[]) => void lines.push(JSON.stringify(a));
    try {
      const { id, token } = await uploadedDevice();
      await handleClaim(db, "POST", claimBody(id, randomBytes(16).toString("hex")), NOW + 1e3, match); // wrong
      await handleClaim(db, "POST", claimBody(id, token), NOW + 2e3, match); // ok
    } finally {
      logger.info = orig.info;
      logger.warn = orig.warn;
    }
    const all = lines.join("\n");
    assert.ok(all.includes("claim_ok") && all.includes("token_mismatch"), all);
    for (const bad of ["Example", "10027", "40.8075", "-73.9626", "MATCHED"]) assert.equal(all.includes(bad), false, `${bad} in ${all}`);
    assert.equal(/[0-9a-f]{32}/.test(all), false, `token-like string in logs: ${all}`);
  });

  it("re-setup: an old expired claim never counts the new page's polling as wrong guesses", async () => {
    // First setup uploaded a claim that was never finished; a day later the sensor is set up again.
    const { id } = await uploadedDevice();
    const later = NOW + 30 * 3600e3;
    const token = randomBytes(16).toString("hex");
    for (let i = 0; i < 25; i++) { // the page polls every 5 s for 2 min before the sensor's upload arrives
      assert.equal((await handleClaim(db, "POST", claimBody(id, token), later + i * 5e3, match)).status, 409);
    }
    const hour = Math.floor(later / 3600e3);
    assert.equal((await db.doc(`claim_attempts/${id}_${hour}`).get()).exists, false);
    // the sensor's upload with this setup's hash replaces the old one; the claim then goes through
    await db.doc(`devices/${id}`).set({ claimTokenHash: sha256Hex(token),
      claimTokenExpires: new Date(later + 24 * 3600e3) }, { merge: true });
    const r = await handleClaim(db, "POST", claimBody(id, token), later + 130e3, match);
    assert.equal(r.status, 200, JSON.stringify(r.body));
  });

  it("expires after 24 h", async () => {
    const { id, token } = await uploadedDevice();
    const r = await handleClaim(db, "POST", claimBody(id, token), NOW + 25 * 3600e3, match);
    assert.equal(r.status, 410);
  });

  it("asks again when the address isn't found; accepts and retries later when the geocoder is down", async () => {
    const a = await uploadedDevice();
    const r = await handleClaim(db, "POST", claimBody(a.id, a.token), NOW + 1e3, noMatch);
    assert.equal(r.status, 422);
    assert.equal(r.body.error, "address_not_found");
    const ok = await handleClaim(db, "POST", claimBody(a.id, a.token), NOW + 2e3, match); // token still valid
    assert.equal(ok.status, 200);
    const b = await uploadedDevice();
    const r2 = await handleClaim(db, "POST", claimBody(b.id, b.token), NOW + 1e3, down);
    assert.equal(r2.status, 200);
    assert.equal(r2.body.located, false);
    assert.equal((await db.doc(`devices/${b.id}`).get()).get("locationPending"), true);
    assert.equal((await db.doc(`private_locations/${b.id}`).get()).get("lat"), undefined);
  });

  it("validates input", async () => {
    const t = randomBytes(16).toString("hex");
    assert.equal((await handleClaim(db, "GET", undefined, NOW, match)).status, 405);
    assert.equal((await handleClaim(db, "POST", Buffer.from("{x"), NOW, match)).status, 400);
    assert.equal((await handleClaim(db, "POST", claimBody("evil", t), NOW, match)).body.error, "bad_link");
    assert.equal((await handleClaim(db, "POST", claimBody("esp8266-1", "zz"), NOW, match)).body.error, "bad_link");
    assert.equal((await handleClaim(db, "POST", claimBody("esp8266-1", t, { zip: "1002" }), NOW, match)).body.error, "bad_zip");
    assert.equal((await handleClaim(db, "POST", claimBody("esp8266-1", t, { address: "" }), NOW, match)).body.error, "bad_address");
    assert.equal((await handleClaim(db, "POST", claimBody("esp8266-1", t, { indoor: "no" }), NOW, match)).body.error, "bad_indoor");
    assert.equal((await handleClaim(db, "POST", Buffer.from("x".repeat(3000)), NOW, match)).status, 413);
  });

  it("rate-limits wrong guesses per device, but never blocks the right token", async () => {
    const { id, token } = await uploadedDevice();
    for (let i = 0; i < CLAIM.maxWrongPerHour; i++) {
      assert.equal((await handleClaim(db, "POST", claimBody(id, randomBytes(16).toString("hex")), NOW + 5e3, match)).status, 409);
    }
    assert.equal((await handleClaim(db, "POST", claimBody(id, randomBytes(16).toString("hex")), NOW + 6e3, match)).status, 429);
    assert.equal((await handleClaim(db, "POST", claimBody(id, token), NOW + 7e3, match)).status, 200); // physical access wins
  });

  it("re-setup within a day: polling against a live leftover claim, then the sensor's upload, then success", async () => {
    // 2026-12-20 bench: an earlier setup's unused claim was still live when the founder set up again.
    const { id } = await uploadedDevice();
    const token = randomBytes(16).toString("hex");
    for (let i = 0; i < 30; i++) { // more than one page run of polling while the sensor reconnects
      assert.equal((await handleClaim(db, "POST", claimBody(id, token), NOW + 60e3 + i * 5e3, match)).status, 409);
    }
    await db.doc(`devices/${id}`).set({ claimTokenHash: sha256Hex(token),
      claimTokenExpires: new Date(NOW + 24 * 3600e3) }, { merge: true });
    const r = await handleClaim(db, "POST", claimBody(id, token), NOW + 215e3, match);
    assert.equal(r.status, 200, JSON.stringify(r.body));
  });
});
