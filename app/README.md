# ProseFire Alerts (iOS, Android, web)

A small Flutter app that **alerts people when a sensor's PM2.5 goes above a level they choose**
(founder decision 2026-12-01, `docs/decisions.md`). No account, no location, English + Spanish.

> **This is not a smoke alarm. It does not replace official warnings or evacuation orders.**
> Every screen and every alert says this. Alerts never use the word "fire": one sensor going up is never a confirmed fire.

## What it does

| Screen | What you see |
|---|---|
| **Home** | Safety line, the sensors you watch (name, AQI color box or raw number, "Working: last reading 3 min ago" / offline / no new reading, your level, "Above your level"), whether push alerts are on, a banner when any sensor is above your level. Pull to refresh; refreshes every 5 min while open. EN/ES switch. |
| **Add a sensor** | Either a **ProseFire code** (from the card, e.g. `FDK7NA`) or a **chip ID** (`esp8266-12345678`, any Sensor.Community-style sensor, through Madavi). The app checks it exists first. Pick a level. |
| **Sensor** | Current reading, a chart (24 h of hourly corrected values, or the last 3 h of raw Madavi readings) with your level as a dashed line, change the level, how alerts reach you, remove. |
| **About and safety** | How alerts work, where the numbers come from, privacy. |

**Levels:** the U.S. EPA AQI categories for PM2.5 (Moderate, Unhealthy for Sensitive Groups, Unhealthy, Very Unhealthy,
Hazardous), using the same breakpoints as the server (`backend/functions/src/lib/aqi.ts`, EPA-403/B-26-003 Table 6;
a test fails if they drift apart), or your own number from 1 to 500 µg/m³.

**Two kinds of sensors:**
- **ProseFire sensors** (our server): EPA-corrected PM2.5 and AQI. **Push alerts** from our server (Firebase Cloud
  Messaging), even when the app is closed, once push is set up (below). Until then, alerts show inside the app.
- **Madavi sensors** (any chip ID): **raw, not corrected** readings, read in an **unofficial** way (Madavi has no
  official API) through our server's cached proxy, so Madavi sees at most about one request per sensor every few
  minutes. Alerts for these are **in-app only**: checked each time the app refreshes while it is open. The app says so.

**In-app alerts** use the same rule as the server: one alert when the reading goes above your level; it clears only
after staying at or below your level for 30 minutes; at most one alert per sensor every 3 hours; never on offline or
stale readings.

## Server side (this repo, `backend/functions`)

| Endpoint | What |
|---|---|
| `GET /api/v1/snapshot.json` | Current corrected values (existing; now allows cross-origin reads) |
| `GET /api/v1/sensor/<code>/history` | Hourly history (existing; now allows cross-origin reads) |
| `POST /api/v1/alerts` | `{token, code, level, ugm3?, lang}` subscribe or change the level. `level` = `moderate`, `usg`, `unhealthy`, `very_unhealthy`, `hazardous` or `custom` (+ `ugm3` 1–500) |
| `DELETE /api/v1/alerts` | `{token, code?}` stop one sensor (or all, with no code) |
| `GET /api/v1/madavi/<chipId>` | Unofficial raw Madavi readings, CDN-cached 3 min |

Alerts are evaluated in the existing 5-minute `publish` job (`src/alerts.ts`). Subscriptions live only on the server
(`alert_subs`, Firestore rules deny every client); the phone's push ID is stored with its SHA-256 as the document ID,
and deleted when Firebase says it is no longer valid, when the sensor's owner deletes their data, or 60 days after the
app last checked in.

## Build and test

```
cd app
flutter pub get
flutter analyze
flutter test
flutter build web                       # build/web; push stays off without the config below
flutter run -d chrome                   # try it (reads https://prosefire-dev.web.app)
```

The server address is one constant, `kApiBase` in `lib/config.dart`. Change it per build:
`--dart-define=API_BASE=https://<your-site>`.

iOS and Android builds need Xcode / the Android toolchain (`flutter doctor`). Checked 2026-12-01 with Flutter 3.44.2:
`flutter build ios --simulator` and `flutter build apk --debug` both build, and the app runs on the iPhone 17 Pro simulator
(iOS 26.5) and an Android 36 emulator (live readings, in-app alert, sensor screen with chart). The platform folders and plugin settings are in place
(Android: app ID `org.prosefire.alerts`, minSdk 24, INTERNET + POST_NOTIFICATIONS; iOS: bundle ID
`org.prosefire.alerts`, iOS 15, background mode "remote notifications").
The name "ProseFire" is a placeholder (decision #1): change the app/bundle IDs **before** the first store release,
because they can't change afterwards.

## Turning on push alerts (founder steps)

Push needs the founder's Firebase login, so these steps are yours. Until they are done, the app works fully
(readings, in-app alerts) and says push alerts aren't set up yet. **None of these files are committed** (they are in
`app/.gitignore`).

1. **Deploy the server part** (it adds `alerts` and `madavi` functions, two Hosting rewrites, TTL policies):
   `cd backend && firebase deploy --project dev --only functions,hosting,firestore`. Then check
   `https://prosefire-dev.web.app/api/v1/madavi/esp8266-11001626` shows raw readings.
2. **Firebase console → prosefire-dev → Project settings → General → Your apps → Add app**, three times:
   - **Android**: package name `org.prosefire.alerts`, nickname "ProseFire Alerts Android". Skip the
     google-services.json download step (the app reads its config from step 5 instead).
   - **Apple (iOS)**: bundle ID `org.prosefire.alerts`. Skip the GoogleService-Info.plist step.
   - **Web**: nickname "ProseFire Alerts web". No Hosting setup needed here.
3. **Web push key:** Project settings → **Cloud Messaging** → Web configuration → **Generate key pair**. Copy the key.
4. **iOS push (needs the paid Apple Developer account):**
   - developer.apple.com → Certificates, IDs & Profiles → **Keys** → **+** → enable **Apple Push Notifications
     service (APNs)** → download the `.p8` file (only once!) and note the Key ID and your Team ID. Keep the `.p8`
     somewhere safe and offline; never put it in the repo.
   - Firebase console → Project settings → **Cloud Messaging** → Apple app configuration → **APNs Authentication Key**
     → Upload the `.p8` with the Key ID and Team ID.
   - Open `app/ios/Runner.xcworkspace` in Xcode → Runner target → **Signing & Capabilities** → pick your team →
     **+ Capability** → **Push Notifications** (Xcode adds the entitlement; the background mode is already set).
5. **Config file:** copy `app/firebase.env.json.example` to `app/firebase.env.json` and fill in each app's values
   from Project settings → General → Your apps (API key, App ID; Project ID and Sender ID = "Project number"), plus the
   web push key from step 3.
6. **Web service worker config:** copy `app/web/firebase-config.js.example` to `app/web/firebase-config.js` and fill in
   the web app's values.
7. Build/run with the config:
   `flutter run --dart-define-from-file=firebase.env.json` (phone) or
   `flutter build web --dart-define-from-file=firebase.env.json`.
8. **Check it (founder, real phone):** add sensor `FDK7NA` with "My own number" = 1 µg/m³ → allow notifications → close
   the app → within ~5–10 min a push arrives with the "not a smoke alarm" line. Then set the level back.
   (A push only comes once; it re-arms after the air stays below your level for 30 min and 3 h have passed.)

**Hosting the web build:** the API allows cross-origin requests to the public endpoints and `/api/v1/alerts`, so the
web build can be served from its own site (for example a second Firebase Hosting site). Push on the web needs HTTPS.

## Dependencies and licenses

| Package | Why | License |
|---|---|---|
| `http` 1.6.0 | Calls to our server | BSD-3-Clause |
| `shared_preferences` 2.5.6 | The watch list on the device | BSD-3-Clause |
| `firebase_core` 5.2.0 | Firebase setup for push | BSD-3-Clause (the native Firebase SDKs it pulls in, and the Firebase JS SDK loaded on the web, are Apache-2.0) |
| `firebase_messaging` 17.1.0 | Push alerts (FCM) | BSD-3-Clause (same note) |
| `flutter_localizations` (Flutter SDK) | Spanish for built-in widgets | BSD-3-Clause |
| `flutter_lints` 6.0.0 (dev only) | Lint rules | BSD-3-Clause |
| `flutter_test` (Flutter SDK, dev only) | Tests | BSD-3-Clause |

No new npm packages: the server uses `firebase-admin` messaging, already a dependency.
Web build size: `main.dart.js` ≈ 2.9 MB uncompressed (Flutter web + CanvasKit, ≈ 40 MB folder including CanvasKit
variants; browsers download only what they use).

## Not verified yet

- iOS and Android on real phones (simulator/emulator only so far), and release/store signing.
- Push on iPhone and on the web: needs step 4 (APNs key + Push Notifications capability; until then iOS logs
  `no valid "aps-environment" entitlement`) and step 3 (web push key; leave `FIREBASE_WEB_VAPID_KEY` empty until then,
  which keeps web push off cleanly).
  **Android push is verified** (2026-12-01, emulator, prosefire-dev): register → subscribe → server push "Air alert: sensor
  FDK7NA … not a smoke alarm …" arrived with the app in the background. The app registers with `firebase_messaging` 17's
  `register()` (a Firebase Installation ID; the server sends to it as `fid`). The Firebase SDK only allows that when it
  is switched on: `firebase_messaging_installation_id_enabled` in `AndroidManifest.xml` and
  `FirebaseMessagingInstallationIdEnabled` in `ios/Runner/Info.plist` (both set; without them `register()` fails with
  "API disabled").
- The deployed CORS header value (`*`): the emulator reflects the caller's origin instead. Until the server part is
  deployed, the **web build** can't read `prosefire-dev.web.app` from another site (checked 2026-12-01 in a browser:
  the screens render, then "Couldn't reach the server" because the current dev server sends no CORS header).
  Phone builds are not affected by CORS.
