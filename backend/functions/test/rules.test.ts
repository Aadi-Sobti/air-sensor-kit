// Firestore rules: deny-by-default (backend.md -> Privacy tests).
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import {
  assertFails,
  initializeTestEnvironment,
  RulesTestEnvironment,
} from "@firebase/rules-unit-testing";
import { collection, deleteDoc, doc, getDoc, getDocs, query, setDoc, where } from "firebase/firestore";

let env: RulesTestEnvironment;

describe("firestore rules (emulator)", () => {
  before(async () => {
    env = await initializeTestEnvironment({
      projectId: process.env.GCLOUD_PROJECT ?? "demo-prosefire",
      firestore: {
        rules: readFileSync(resolve(__dirname, "../../../firestore.rules"), "utf8"),
        host: "127.0.0.1",
        port: 8080,
      },
    });
  });

  after(async () => {
    await env?.cleanup();
  });

  for (const path of ["private_locations/esp8266-1", "devices/esp8266-1", "public_sensors/esp8266-1", "anything/x",
    "alert_subs/0123abcd", "alert_attempts/x_1", "app_accounts/someone"]) {
    it(`unauthenticated client cannot read or write ${path}`, async () => {
      const db = env.unauthenticatedContext().firestore();
      await assertFails(getDoc(doc(db, path)));
      await assertFails(setDoc(doc(db, path), { a: 1 }));
    });
  }

  it("signed-in client cannot read private_locations", async () => {
    const db = env.authenticatedContext("someone").firestore();
    await assertFails(getDoc(doc(db, "private_locations/esp8266-1")));
  });

  it("signed-in client cannot read, list or write alert subscriptions (push tokens)", async () => {
    await env.withSecurityRulesDisabled(async (ctx) => {
      await setDoc(doc(ctx.firestore(), "alert_subs/abc"), { token: "t", devices: ["esp8266-1"] });
    });
    const db = env.authenticatedContext("someone").firestore();
    await assertFails(getDoc(doc(db, "alert_subs/abc")));
    await assertFails(getDocs(query(collection(db, "alert_subs"), where("devices", "array-contains", "esp8266-1"))));
    await assertFails(setDoc(doc(db, "alert_subs/abc"), { token: "mine" }));
    await assertFails(deleteDoc(doc(db, "alert_subs/abc")));
  });
});
