// ProseFire Alerts endpoints over HTTP on the functions emulator: routing, CORS, cache headers. Never reaches Madavi
// (only invalid chip IDs are sent here, which are rejected before any outside request).
import { strict as assert } from "node:assert";

const PROJECT = process.env.GCLOUD_PROJECT ?? "demo-prosefire";
const fn = (name: string) => `http://127.0.0.1:5001/${PROJECT}/us-east1/${name}`;
const ORIGIN = "http://localhost:7357";
const H = { Origin: ORIGIN };
// Deployed, these functions answer "*" (the cors option in src/index.ts). The emulator's own CORS debug mode reflects
// the caller's origin instead, so here either value shows that cross-origin calls are allowed.
const allowed = (r: Response) => assert.ok(["*", ORIGIN].includes(r.headers.get("access-control-allow-origin") ?? ""),
  `no CORS header: ${r.headers.get("access-control-allow-origin")}`);

describe("alerts + madavi functions over HTTP (emulator)", () => {
  it("alerts: CORS preflight, validation, no caching", async () => {
    const pre = await fetch(fn("alerts"), { method: "OPTIONS", headers: { ...H, "Access-Control-Request-Method": "POST" } });
    assert.equal(pre.status, 204);
    allowed(pre);
    assert.match(pre.headers.get("access-control-allow-methods") ?? "", /POST.*DELETE/);
    const r = await fetch(fn("alerts"), { method: "POST", headers: { ...H, "Content-Type": "application/json" },
      body: JSON.stringify({ token: "x" }) });
    assert.equal(r.status, 400);
    assert.equal(((await r.json()) as { error: string }).error, "bad_token");
    assert.equal(r.headers.get("cache-control"), "no-store");
    allowed(r);
  });

  it("account: CORS preflight allows the sign-in header; no sign-in, no data; no caching", async () => {
    const pre = await fetch(fn("account"), { method: "OPTIONS", headers: { ...H, "Access-Control-Request-Method": "PUT",
      "Access-Control-Request-Headers": "authorization,content-type" } });
    assert.equal(pre.status, 204);
    allowed(pre);
    assert.match(pre.headers.get("access-control-allow-headers") ?? "", /authorization/i);
    const r = await fetch(fn("account"), { headers: { ...H, Authorization: "Bearer not-a-real-firebase-token-xx" } });
    assert.equal(r.status, 401);
    assert.equal(((await r.json()) as { error: string }).error, "not_signed_in");
    assert.equal(r.headers.get("cache-control"), "no-store");
    allowed(r);
  });

  it("madavi: rejects bad chip IDs (cached), GET only", async () => {
    const r = await fetch(`${fn("madavi")}/api/v1/madavi/esp8266-12'x`, { headers: H });
    assert.equal(r.status, 400);
    assert.match(r.headers.get("cache-control") ?? "", /s-maxage=86400/);
    allowed(r);
    assert.equal((await fetch(`${fn("madavi")}/api/v1/madavi/esp8266-1`, { method: "POST" })).status, 405);
  });

  it("snapshot allows cross-origin reads (public data)", async () => {
    const r = await fetch(fn("snapshot"), { headers: H });
    assert.equal(r.status, 200);
    allowed(r);
  });
});
