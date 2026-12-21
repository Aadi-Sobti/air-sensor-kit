// ProseFire Alerts accounts (2026-12-20): sign-in required, list validation, save / read back / delete, with a fake
// token verifier (no real Firebase Auth) on the Firestore emulator.
import { strict as assert } from "node:assert";

import { getApps, initializeApp } from "firebase-admin/app";
import { Firestore, getFirestore } from "firebase-admin/firestore";

import { ACCOUNTS, AccountDeps, handleAccount, normalizeSensor, parseSensorList } from "../src/accounts";

const PROJECT = process.env.GCLOUD_PROJECT ?? "demo-prosefire";
const NOW = Date.UTC(2026, 11, 20, 12, 0, 0);
const GOOD = "header.payload-for-alice.signature";
const BOB = "header.payload-for-bob.signature";
let db: Firestore;
let deleted: string[] = [];

const deps = (over: Partial<AccountDeps> = {}): AccountDeps => ({
  verify: async (t) => (t === GOOD ? "uid-alice" : t === BOB ? "uid-bob" : null),
  deleteUser: async (uid) => {
    deleted.push(uid);
  },
  ...over,
});
const call = (method: string, token: string | undefined, body?: unknown, d = deps()) => handleAccount(db, d, {
  method, authorization: token === undefined ? undefined : `Bearer ${token}`,
  rawBody: body === undefined ? undefined : Buffer.from(typeof body === "string" ? body : JSON.stringify(body)),
}, NOW);

const pf = (id: string, level: unknown = { key: "usg", above: 35.4 }, name: unknown = null) => ({ source: "prosefire", id, level, name });

describe("accounts (unit)", () => {
  it("normalizes sensors like the app, and rejects anything else", () => {
    assert.deepEqual(normalizeSensor(pf(" k7q2-mx ", { key: "unhealthy", above: 1 }, " Home ")),
      { source: "prosefire", id: "K7Q2MX", level: { key: "unhealthy", above: 55.4 }, name: "Home" }); // category: server's number
    assert.deepEqual(normalizeSensor({ source: "madavi", id: "11001626", level: { key: "custom", above: 12.34 } }),
      { source: "madavi", id: "esp8266-11001626", level: { key: "custom", above: 12.3 }, name: null });
    assert.equal(normalizeSensor(pf("AB")), null);
    assert.equal(normalizeSensor({ source: "purpleair", id: "123", level: { key: "usg" } }), null);
    assert.equal(normalizeSensor(pf("ABCD", { key: "good", above: 0 })), null);
    assert.equal(normalizeSensor(pf("ABCD", { key: "custom", above: 900 })), null);
    assert.equal(normalizeSensor(pf("ABCD", undefined, 5)), null);
    assert.equal(normalizeSensor(pf("ABCD", { key: "usg" }, "x".repeat(200)))?.name?.length, ACCOUNTS.maxNameLength);
  });

  it("a list must be all valid, without repeats, and not too long", () => {
    assert.equal(parseSensorList([pf("ABCD"), pf("abcd")]), null);
    assert.equal(parseSensorList([pf("ABCD"), { nope: 1 }]), null);
    assert.equal(parseSensorList(Array.from({ length: ACCOUNTS.maxSensors + 1 }, (_, i) => pf(`AB${String(i).padStart(4, "0")}`))), null);
    assert.equal(parseSensorList({}), null);
    assert.deepEqual(parseSensorList([]), []);
  });
});

describe("accounts (Firestore emulator)", () => {
  before(() => {
    if (!getApps().length) initializeApp({ projectId: PROJECT });
    db = getFirestore();
  });
  beforeEach(async () => {
    deleted = [];
    await db.recursiveDelete(db.collection("app_accounts"));
  });

  it("refuses requests without a valid sign-in", async () => {
    assert.deepEqual((await call("GET", undefined)).status, 401);
    assert.deepEqual((await call("GET", "not-a-real-token-at-all-xx")).body, { ok: false, error: "not_signed_in" });
    assert.equal((await call("GET", GOOD, undefined, deps({ verify: async () => { throw new Error("revoked"); } }))).status, 401);
    assert.equal((await call("POST", GOOD, {})).status, 405);
  });

  it("an account starts empty, then reads back exactly what was saved", async () => {
    assert.deepEqual((await call("GET", GOOD)).body, { ok: true, sensors: [], updatedAt: null });
    const list = [pf("FDK7NA", { key: "custom", above: 20 }, "Home"), { source: "madavi", id: "esp8266-11001626", level: { key: "usg", above: 35.4 }, name: null }];
    assert.deepEqual((await call("PUT", GOOD, { sensors: list })).body, { ok: true, updatedAt: NOW });
    assert.deepEqual((await call("GET", GOOD)).body, { ok: true, sensors: list, updatedAt: NOW });
    // someone else never sees it
    assert.deepEqual((await call("GET", BOB)).body, { ok: true, sensors: [], updatedAt: null });
  });

  it("a bad list saves nothing", async () => {
    await call("PUT", GOOD, { sensors: [pf("FDK7NA")] });
    assert.equal((await call("PUT", GOOD, { sensors: [pf("FDK7NA"), pf("X")] })).status, 400);
    assert.equal((await call("PUT", GOOD, "{not json")).status, 400);
    assert.equal((await call("PUT", GOOD, { sensors: [], pad: "x".repeat(ACCOUNTS.maxBodyBytes) })).status, 400);
    assert.deepEqual(((await call("GET", GOOD)).body.sensors as unknown[]).length, 1);
  });

  it("delete removes the saved list and the sign-in account", async () => {
    await call("PUT", GOOD, { sensors: [pf("FDK7NA")] });
    assert.deepEqual((await call("DELETE", GOOD)).body, { ok: true });
    assert.deepEqual(deleted, ["uid-alice"]);
    assert.equal((await db.doc("app_accounts/uid-alice").get()).exists, false);
    // the sign-in account was already gone: still fine
    const gone = deps({ deleteUser: async () => { throw Object.assign(new Error("x"), { code: "auth/user-not-found" }); } });
    assert.equal((await call("DELETE", GOOD, undefined, gone)).status, 200);
    // Auth trouble: tell the app to try again (it keeps the person signed in)
    const down = deps({ deleteUser: async () => { throw Object.assign(new Error("x"), { code: "auth/internal-error" }); } });
    assert.equal((await call("DELETE", GOOD, undefined, down)).status, 503);
  });
});
