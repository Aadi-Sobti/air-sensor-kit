# Cloud cost estimates

## Readings storage (decision #4): cost table, 2026-11-21

**Prices used** (USD, list price, us-central1, read 2026-11-21; us-east1 should be the same tier, so re-check at deploy):
- Firestore Standard edition (https://cloud.google.com/firestore/pricing): reads $0.03 / 100K, writes $0.09 / 100K,
  deletes $0.01 / 100K, stored data $0.000205479 per GiB-hour (≈ $0.15 per GiB-month). Free per day: 50K reads,
  20K writes, 20K deletes, 1 GiB stored (≈ 1.5M reads + 600K writes per month).
- Cloud Run functions, request-based billing (https://cloud.google.com/run/pricing): $0.000024 per vCPU-second,
  $0.0000025 per GiB-second, $0.40 per million requests. Free per month: 180K vCPU-s, 360K GiB-s, 2M requests.
- Cloud Storage (https://firebase.google.com/pricing, legacy default bucket): $0.026 per GB-month after 5 GB free.
  Used as an upper bound for the archive.

**Assumptions** (check them with real numbers in the M4 soak):
- One upload every 2.5 min (provisional decision #6) = **17,280 uploads per sensor per month**.
- Ingest uses about 100 ms per request, on the smallest instance (0.167 vCPU, 256 MiB, concurrency 1).
- Retention in Firestore: per-reading documents are about 1 KB each including indexes. Hourly documents hold about
  24 readings at ~100 bytes each, plus small fields.
- The public snapshot reads one document per sensor every 5 min = 8,640 reads per sensor per month.
- Monthly totals are after the free tier, at month 12 (storage keeps growing for designs that keep raw data in Firestore).

| Design | 100 sensors | 1,000 sensors | 10,000 sensors | Notes |
|---|---|---|---|---|
| **A. One Firestore doc per reading** + update `devices/{id}` each upload (2 writes, 1 read per upload) | ≈ $4 | ≈ $75 | ≈ $820 | Storage grows ~17 MB per sensor per month and never stops (2 TB at 10K sensors after a year ≈ $310/mo of that) |
| **B. Hourly bucket doc per sensor** (`readings_hourly/{id}_{hour}`, map keyed by reading time) + 35-day TTL in Firestore + a nightly gzip archive of raw readings to Cloud Storage (1 write, ~1 read per upload; registry cached in memory) | **≈ $2** | **≈ $37** | **≈ $380** | Firestore holds only ~35 days (~2.5 MB per sensor). Raw data is kept forever in the archive (≈ $2/mo at 10K sensors after a year) |
| C. Like B, but no archive: rely on Sensor.Community's public archive for raw history | ≈ $2 | ≈ $37 | ≈ $378 | Saves almost nothing, and we'd lose control of our own raw data |

Rough split for B at 10K sensors: Firestore writes ≈ $155, Firestore reads ≈ $78, ingest compute + requests ≈ $143,
storage + archive ≈ $6.

**Levers if costs climb:** uploading every 5 min instead of 2.5 halves writes, requests, and compute (≈ −45%).
Batching readings on the device (the phase-2 offline buffer already sends an array) cuts requests further.

**Retention mechanics (deployed 2026-11-21):** Firestore TTL policies delete `readings_hourly` 35 days after the
hour and `claim_attempts` after 2 h (TTL deletes: $0.01 / 100K). The per-reading map (`r`) is exempt from indexing,
so each upload writes one document without dozens of index entries.

**Choice (provisional, under the founder's 2026-11-21 permission): B.** It is the cheapest at every size, keeps raw
data forever (needed because corrections are versioned and re-run), and makes idempotency free: a re-sent reading
lands on the same map key.

## Map + snapshot (M7, measured 2026-11-21; corrected after the M7 review)
- One map visit downloads ≈ 1.1 MB from our own Hosting (map tiles 712 KB, fonts 95 KB, code 296 KB compressed) plus the
  snapshot (≈ 26 B/sensor compressed: ≈ 3 KB at 100 sensors, ≈ 264 KB at 10K). Repeat visits are mostly browser-cached.
  Hosting: 10 GB/month transfer free, then $0.15/GB (https://firebase.google.com/docs/hosting/usage-quotas-pricing) →
  ≈ 9,000 first visits/month free, then ≈ $0.17 per 1,000 visits (+ ≈ $0.04 per 1,000 at 10K sensors for the snapshot).
  Basemap 36 MB + fonts 0.8 MB of Hosting storage (10 GB free).
- `publish` every 5 min, per sensor per month at list price ($0.03/100K reads, $0.09/100K writes):
  current-hour read 8,640 + public_sensors read 8,640 + finished-hour reads ≈ 1,440 (incl. one late re-roll) ≈ 18,700
  reads ≈ **$0.0056**; public_sensors writes ≈ 1,440 ≈ $0.0013. ≈ $0.007/sensor/month → ≈ $70/month at 10K sensors
  (≈ $0.70 at 100). Lever: run every 10 min (halves it).
- Snapshot document: stored gzip-compressed (≈ 264 KB at 10K sensors; Firestore's 1 MiB limit ≈ 35K sensors). CDN-cached
  (s-maxage 120 s) → ≈ 1 read per 2 min per CDN edge, independent of visitors.
- Nightly raw archive: one query over the previous day's hourly docs (24 reads/sensor/day = 720/month ≈ $0.0002) and one
  gzipped file per day (≈ 3 KB/sensor/day compressed → ≈ 11 GB/year at 10K sensors; Storage ≈ $0.026/GB-month).
- Cloud Scheduler: 2 jobs (publish, archive): free (3 jobs free per billing account, https://cloud.google.com/scheduler/pricing).
- External calls: NWS once per station per run (a handful for NYC), Census once per newly set-up sensor.

## Owner page + notices (M7b, 2026-11-21)
- Owner page loads: 1 session check (1–2 reads) + 26 reads per sensor view (24 hourly docs for "uploads received",
  location, map entry) → ≈ $0.000008 per view; negligible.
- Web push: free (browser push services). Sending happens inside the publish job; only on online → offline changes.
- Secret Manager: 3 secrets (owner key, VAPID public/private); within the free tier (6 active versions, 10K accesses/month;
  https://cloud.google.com/secret-manager/pricing). Each cold start reads them once.
- Delete my data: a batch of deletes (≈ 720 hourly docs per month of history) + the archive purge rewrites one file per
  archived day once (Storage ops ≈ $0.005/1,000).

## Sensor.Community forwarding (M8, 2026-11-22)
- One Cloud Tasks task per accepted upload from a registered sensor when the flag is on (≈ 17,280/sensor/month).
  Cloud Tasks bills "an API call or push delivery attempt" (https://cloud.google.com/tasks/pricing): each task is ≥ 2
  operations (create + delivery), plus retries → ≈ 34,560/sensor/month. First 1M operations/month free, then $0.40/M
  → free up to ~28 sensors, then ≈ $0.014/sensor/month (corrected after the M8 review; I'd first counted half).
- The worker is one more function invocation per upload, sharing Cloud Run's free 2M requests/month with ingest
  (≈ 34,560 invocations/sensor/month together) → ingest + worker stay free up to ~57 sensors, then ≈ $0.007/sensor/month
  for requests plus a little CPU. Flag OFF (now): $0.

## Kit hardware: PMS5003T instead of PMS5003 (decision 2026-12-01; prices checked 2026-12-01, UNVERIFIED)
**Per-kit difference vs the PMS5003: probably $0 to +$5, not confirmed.** I could not open any supplier page that
lists the PMS5003T, so every PMS5003T price below comes from search-engine result snippets, not from the page itself:
| Supplier listing | What the snippet showed | Page check |
|---|---|---|
| AliExpress, one listing selling both models as options ([3256802879548406](https://www.aliexpress.us/item/3256802879548406.html)) | $17.32 (sale; $24.06 list), per-option prices not shown | Redirects to a login page: not opened |
| AliExpress PMS5003T listing ([3256805129636420](https://www.aliexpress.us/item/3256805129636420.html)) | $17.29 incl. import charges | Not opened (same site) |
| eBay PMS5003T ([145915275443](https://www.ebay.com/itm/145915275443)) | $31.37 | eBay returns 403 to automated requests: not opened |
| AirGradient (spare part for its Open Air monitor) | $30.00 | Store page is rendered by JavaScript: no price in the page text |
| Evelta (India), plain **PMS5003** only ([plantower](https://evelta.com/plantower/)) | ₹1,610.70 ex-GST (≈ $19); no PMS5003T listed | Opened |

- Compared with the 2026-11-30 SHT41 plan (+$6.90/kit plus a 4-wire cable to pack), the PMS5003T is cheaper or about
  the same and adds no part, wire or packing step.
- **Founder:** read the PMS5003 and PMS5003T prices off one seller's page (or a Plantower distributor quote) when
  ordering the bench units, and replace this estimate with the real numbers.
- **Cloud cost:** two more numbers per reading (`t`, `h`, ≈ 16 bytes in the hourly doc; none when not measured) and
  three small fields in the hour's health. No extra reads or writes: ≈ $0/month at any fleet size.

## ProseFire Alerts: push alerts + Madavi proxy (2026-12-01, estimate)
Prices as above (Firestore $0.03/100K reads, $0.09/100K writes; Cloud Run functions $0.000024/vCPU-s,
$0.0000025/GiB-s, $0.40/M requests; Hosting $0.15/GB after 10 GB/month). **FCM is free** ("Cloud Messaging (FCM) |
No-cost", https://firebase.google.com/pricing). Amounts are what alerts ADD at list price, ignoring free tiers (which
the rest of the system already uses up at 1,000 sensors). Assumes **3 phones per sensor**.

| What | Per unit | 100 sensors | 1,000 sensors |
|---|---|---|---|
| Subscriptions: each phone re-sends each sensor about once a day (≈ 7 reads + 3 writes + 1 small function call each) | ≈ 210 reads + 90 writes + 30 calls per subscription/month | ≈ $0.06 | ≈ $0.60 |
| Alert checks in the 5-min `publish` job: **0 extra reads** while every reading is below everyone's level (a per-sensor summary rides on the `public_sensors` doc the job already reads). Only while a sensor is above someone's level, or an alert is clearing: 1 query (≈ 3 reads), writes only on state changes. Assumed 5 % of runs (bad-air hours) | ≈ 1,300 reads/sensor/month | ≈ $0.04 | ≈ $0.40 |
| Sending alerts (FCM) | free | $0 | $0 |
| App reading the whole snapshot every 5 min while open (≈ 26 B/sensor gzipped; open ≈ 1 h/day per phone) | ≈ 360 fetches/phone/month | ≈ $0.04 (0.3 GB) | ≈ $4.20 (28 GB) |
| **Total** | | **≈ $0.15/month** | **≈ $5.20/month** |

**Madavi proxy** (`GET /api/v1/madavi/<chipId>`, per sensor someone watches by chip ID): CDN-cached 3 min, so at most
≈ 20 function calls per hour per sensor per CDN location, however many phones watch it. Each call mostly waits on
Madavi (≈ 0.5–1 s on the smallest instance, 0.167 vCPU / 256 MiB) ≈ $0.000005. Typical (apps open ≈ 1 h/day):
≈ 600 calls/sensor/month ≈ **$0.003/sensor** → ≈ $0.30 per 100, ≈ $3 per 1,000 watched sensors. Worst case (an app open
all the time): ≈ 14,400 calls ≈ $0.07/sensor → ≈ $7 per 100, ≈ $70 per 1,000. Hosting transfer ≈ 5 KB per response: small.
Levers: longer s-maxage (5–10 min), or fewer points per response.

**Levers if alerts grow:** a per-sensor current-value endpoint (instead of the whole snapshot) cuts the app's transfer
at 1,000+ sensors; re-sync subscriptions weekly instead of daily (FCM itself says weekly is enough,
https://firebase.google.com/docs/cloud-messaging/manage-tokens).
