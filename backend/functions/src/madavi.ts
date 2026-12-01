// GET /api/v1/madavi/<chipId> : a small, cached proxy for Madavi's raw readings (ProseFire Alerts, founder decision
// 2026-12-01). Lets the app add ANY Sensor.Community-style sensor by chip ID, without every phone calling Madavi
// (CDN cache s-maxage 180 s + a per-instance cache, so Madavi gets at most about one request per sensor per few
// minutes) and without browser CORS problems.
//
// UNOFFICIAL: Madavi (api-rrd.madavi.de, Sensor.Community's graph server) has no official read API and publishes no
// terms (checked 2026-11-30). The only read that works is its Grafana query endpoint. Facts checked 2026-12-01 with one
// manual request (never from tests): POST https://api-rrd.madavi.de:3000/grafana/api/ds/query with an InfluxDB raw
// query on datasource uid zVHIU1WMz returns {results:{A:{frames:[{schema:{name:"sensors.PMS_P2"}, data:{values:
// [[ms...],[value...]]}}]}}}; an unknown chip ID or no recent data gives frames: []. PMS_P2 = PM2.5, PMS_P1 = PM10,
// PMS_P0 = PM1 (airrohr names; SDS011 sensors use SDS_P2/SDS_P1). Readings are RAW: not corrected, not checked.
const MADAVI_QUERY_URL = "https://api-rrd.madavi.de:3000/grafana/api/ds/query";
const DATASOURCE_UID = "zVHIU1WMz";
const USER_AGENT = "ProseFire Alerts proxy (https://github.com/Aadi-Sobti/air-sensor-kit)";

export const MADAVI_PROXY = {
  timeoutMs: 5000,
  windowHours: 3, // short chart + newest value
  cacheMs: 3 * 60e3, // per-instance cache, same as the CDN's s-maxage
  cacheMax: 500,
  maxPoints: 200,
};
export const MADAVI_NOTE = "Unofficial raw readings from Madavi (Sensor.Community's graph server). Not corrected and not checked by ProseFire.";

export type MadaviFetch = (url: string, init: { method: string; headers: Record<string, string>; body: string; signal: AbortSignal }) =>
  Promise<{ ok: boolean; status: number; json: () => Promise<unknown> }>;
export const httpMadaviFetch: MadaviFetch = (url, init) => fetch(url, init);

export function isChipId(id: string): boolean {
  return /^esp8266-\d{1,10}$/.test(id);
}

/** The InfluxDB query (the chip ID is validated first, so nothing can be injected). */
export function madaviQuery(chipId: string): string {
  if (!isChipId(chipId)) throw new Error("bad chip id");
  return `SELECT "PMS_P0","PMS_P1","PMS_P2","SDS_P1","SDS_P2" FROM "sensors" WHERE "node" = '${chipId}' AND time > now() - ${MADAVI_PROXY.windowHours}h`;
}

type Frame = { schema?: { name?: string }; data?: { values?: unknown[][] } };

/** Grafana frames -> newest values + a PM2.5 series (oldest first). Prefers the PMS (Plantower) fields. */
export function parseFrames(raw: unknown): { sensor: "PMS" | "SDS" | null; latest: Record<string, number | null> | null; points: [number, number][] } {
  const frames = ((raw as { results?: { A?: { frames?: Frame[] } } })?.results?.A?.frames ?? []) as Frame[];
  const series = new Map<string, [number, number][]>();
  for (const f of frames) {
    const name = String(f?.schema?.name ?? "").replace(/^sensors\./, "");
    const [ts, vals] = f?.data?.values ?? [];
    if (!Array.isArray(ts) || !Array.isArray(vals)) continue;
    const pts: [number, number][] = [];
    ts.forEach((t, i) => {
      const v = vals[i];
      if (typeof t === "number" && typeof v === "number" && Number.isFinite(v) && v >= 0 && v < 5000) pts.push([Math.floor(t / 1000), v]);
    });
    pts.sort((a, b) => a[0] - b[0]);
    if (pts.length) series.set(name, pts);
  }
  const sensor = series.has("PMS_P2") ? "PMS" : series.has("SDS_P2") ? "SDS" : null;
  if (!sensor) return { sensor: null, latest: null, points: [] };
  const pm25 = series.get(`${sensor}_P2`)!;
  const [ts, v] = pm25[pm25.length - 1];
  const at = (name: string) => series.get(name)?.find((p) => p[0] === ts)?.[1] ?? null;
  return {
    sensor,
    latest: { ts, pm25: v, pm10: at(`${sensor}_P1`), pm1: sensor === "PMS" ? at("PMS_P0") : null },
    points: pm25.slice(-MADAVI_PROXY.maxPoints),
  };
}

export interface MadaviResponse { status: number; cache: string; body: Record<string, unknown> }
const cache = new Map<string, { until: number; out: MadaviResponse }>();
export function clearMadaviCache(): void {
  cache.clear();
}

export async function handleMadavi(chipId: string, f: MadaviFetch = httpMadaviFetch, nowMs = Date.now()): Promise<MadaviResponse> {
  if (!isChipId(chipId)) {
    return { status: 400, cache: "public, max-age=3600, s-maxage=86400", body: { ok: false, error: "bad_chip_id" } };
  }
  const hit = cache.get(chipId);
  if (hit && nowMs < hit.until) return hit.out;
  let out: MadaviResponse;
  const base = { source: "madavi", unofficial: true, raw: true, note: MADAVI_NOTE, chipId };
  try {
    const r = await f(MADAVI_QUERY_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json", "User-Agent": USER_AGENT },
      body: JSON.stringify({
        queries: [{ refId: "A", datasource: { uid: DATASOURCE_UID }, rawQuery: true, resultFormat: "time_series", query: madaviQuery(chipId) }],
        from: `now-${MADAVI_PROXY.windowHours}h`, to: "now",
      }),
      signal: AbortSignal.timeout(MADAVI_PROXY.timeoutMs),
    });
    if (!r.ok) throw new Error(`madavi ${r.status}`);
    const p = parseFrames(await r.json());
    out = p.latest
      ? { status: 200, cache: "public, max-age=60, s-maxage=180", body: { ok: true, ...base, sensor: p.sensor, latest: p.latest, points: p.points, fetched: Math.floor(nowMs / 1000) } }
      : { status: 404, cache: "public, max-age=60, s-maxage=180", body: { ok: false, error: "no_recent_data", ...base } };
  } catch {
    // Madavi down or slow: cache the failure briefly too, so a busy moment doesn't pile requests onto it.
    out = { status: 502, cache: "public, max-age=30, s-maxage=60", body: { ok: false, error: "madavi_unavailable", ...base } };
  }
  if (cache.size >= MADAVI_PROXY.cacheMax) cache.delete(cache.keys().next().value as string);
  cache.set(chipId, { until: nowMs + (out.status === 502 ? 60e3 : MADAVI_PROXY.cacheMs), out });
  return out;
}
