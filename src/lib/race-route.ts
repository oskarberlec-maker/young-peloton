import { dataOrigin } from './site';

/**
 * Race routes (map + elevation profile).
 *
 * Routes are published only from a GPX that the organiser (or federation) has made public.
 * Each one is listed in /public/data/routes/index.json with its source and the edition it
 * belongs to, so a previous year's course is never presented as the current one.
 * See docs/race-routes.md for how to add a route.
 */
export type RouteIndexEntry = {
  /** GPX file name inside /public/data/routes/. */
  file: string;
  /** Edition (year) of the race that the GPX describes. */
  edition: number;
  /** Public page where the organiser published the route. */
  sourceUrl: string;
  /** ISO date when the GPX was downloaded and checked. */
  checkedAt: string;
  /** Optional note, e.g. "Stage 2" or "Provisional course". */
  note?: string;
};
export type RouteIndex = Record<string, RouteIndexEntry>;

export type RoutePoint = { lat: number; lon: number; ele: number | null; /** cumulative km */ km: number };
export type RouteStats = {
  distanceKm: number;
  ascentM: number | null;
  descentM: number | null;
  minEle: number | null;
  maxEle: number | null;
  /** Start and finish within 300 m of each other. */
  loop: boolean;
};

const ROUTES_ROOT = '/data/routes/';
const SAFE_FILE = /^[a-z0-9][a-z0-9._-]{0,120}\.gpx$/i;

const EARTH_RADIUS_KM = 6371.0088;
export function haversineKm(a: { lat: number; lon: number }, b: { lat: number; lon: number }) {
  const rad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * rad, dLon = (b.lon - a.lon) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * EARTH_RADIUS_KM * Math.asin(Math.min(1, Math.sqrt(h)));
}

/** Reads track points (or route points, if there is no track) from GPX text. */
export function parseGpx(xml: string): RoutePoint[] {
  const doc = new DOMParser().parseFromString(xml, 'application/xml');
  if (doc.getElementsByTagName('parsererror').length) throw new Error('The GPX file could not be read.');
  let nodes = Array.from(doc.getElementsByTagNameNS('*', 'trkpt'));
  if (!nodes.length) nodes = Array.from(doc.getElementsByTagNameNS('*', 'rtept'));
  const points: RoutePoint[] = [];
  for (const node of nodes) {
    const lat = Number(node.getAttribute('lat')), lon = Number(node.getAttribute('lon'));
    if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) continue;
    const eleText = node.getElementsByTagNameNS('*', 'ele')[0]?.textContent?.trim();
    const eleNum = eleText ? Number(eleText) : NaN;
    const prev = points[points.length - 1];
    const km = prev ? prev.km + haversineKm(prev, { lat, lon }) : 0;
    points.push({ lat, lon, ele: Number.isFinite(eleNum) ? eleNum : null, km });
  }
  if (points.length < 2) throw new Error('The GPX file contains no route.');
  return points;
}

/**
 * Distance and climbing. Elevation gain counts only changes larger than a small threshold,
 * so GPS/DEM noise does not inflate it; numbers are approximate and labelled as such.
 */
export function routeStats(points: RoutePoint[], thresholdM = 4): RouteStats {
  const first = points[0], last = points[points.length - 1];
  const distanceKm = last ? last.km : 0;
  const loop = !!first && !!last && points.length > 2 && haversineKm(first, last) < 0.3;
  const withEle = points.filter((p): p is RoutePoint & { ele: number } => p.ele !== null);
  // Elevation is only meaningful when (almost) every point has it.
  if (withEle.length < Math.max(2, points.length * 0.9)) return { distanceKm, ascentM: null, descentM: null, minEle: null, maxEle: null, loop };
  let ascent = 0, descent = 0, anchor = withEle[0]!.ele, min = anchor, max = anchor;
  for (const p of withEle) {
    if (p.ele < min) min = p.ele;
    if (p.ele > max) max = p.ele;
    const diff = p.ele - anchor;
    if (diff >= thresholdM) { ascent += diff; anchor = p.ele; }
    else if (diff <= -thresholdM) { descent -= diff; anchor = p.ele; }
  }
  return { distanceKm, ascentM: Math.round(ascent), descentM: Math.round(descent), minEle: Math.round(min), maxEle: Math.round(max), loop };
}

/** Keeps at most `max` points, always including the first and last. */
export function downsample<T>(points: T[], max: number): T[] {
  if (points.length <= max || max < 2) return points;
  const step = (points.length - 1) / (max - 1);
  return Array.from({ length: max }, (_, i) => points[Math.round(i * step)]!);
}

/** Index of the point closest to a distance along the route (points sorted by km). */
export function pointAtKm(points: RoutePoint[], km: number): number {
  let lo = 0, hi = points.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (points[mid]!.km < km) lo = mid + 1; else hi = mid;
  }
  if (lo > 0 && Math.abs(points[lo - 1]!.km - km) < Math.abs(points[lo]!.km - km)) return lo - 1;
  return lo;
}

export function validRouteEntry(value: unknown): value is RouteIndexEntry {
  if (!value || typeof value !== 'object') return false;
  const v = value as Record<string, unknown>;
  return typeof v['file'] === 'string' && SAFE_FILE.test(v['file'])
    && typeof v['edition'] === 'number' && v['edition'] >= 2020 && v['edition'] <= 2100
    && typeof v['sourceUrl'] === 'string' && /^https:\/\//i.test(v['sourceUrl'])
    && typeof v['checkedAt'] === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v['checkedAt'])
    && (v['note'] === undefined || typeof v['note'] === 'string');
}

/** Link to an officially published route (road book, technical guide, route page). */
export type RouteLinkKind = 'roadbook' | 'guide' | 'map' | 'page';
export type RouteLink = { url: string; kind: RouteLinkKind; edition: number };
export type RouteLinks = Record<string, RouteLink[]>;
const LINK_KINDS: readonly RouteLinkKind[] = ['roadbook', 'guide', 'map', 'page'];

export function validRouteLink(value: unknown): value is RouteLink {
  if (!value || typeof value !== 'object') return false;
  const v = value as Record<string, unknown>;
  return typeof v['url'] === 'string' && /^https:\/\//i.test(v['url']) && v['url'].length <= 1500
    && LINK_KINDS.includes(v['kind'] as RouteLinkKind)
    && typeof v['edition'] === 'number' && v['edition'] >= 2020 && v['edition'] <= 2100;
}

let linksPromise: Promise<RouteLinks> | undefined;
export function loadRouteLinks(): Promise<RouteLinks> {
  linksPromise ??= fetch(dataOrigin() + ROUTES_ROOT + 'links.json')
    .then(r => (r.ok ? r.json() : {}))
    .then((raw: unknown) => {
      const links: RouteLinks = {};
      if (raw && typeof raw === 'object') {
        for (const [id, list] of Object.entries(raw as Record<string, unknown>)) {
          const valid = Array.isArray(list) ? list.filter(validRouteLink) : [];
          if (valid.length) links[id] = valid;
        }
      }
      return links;
    })
    .catch(() => { linksPromise = undefined; return {}; });
  return linksPromise;
}

let indexPromise: Promise<RouteIndex> | undefined;
export function loadRouteIndex(): Promise<RouteIndex> {
  indexPromise ??= fetch(dataOrigin() + ROUTES_ROOT + 'index.json')
    .then(r => (r.ok ? r.json() : {}))
    .then((raw: unknown) => {
      const index: RouteIndex = {};
      if (raw && typeof raw === 'object') {
        for (const [id, entry] of Object.entries(raw as Record<string, unknown>)) if (validRouteEntry(entry)) index[id] = entry;
      }
      return index;
    })
    .catch(() => { indexPromise = undefined; return {}; });
  return indexPromise;
}

export async function loadRoute(entry: RouteIndexEntry, signal?: AbortSignal): Promise<RoutePoint[]> {
  const resp = await fetch(dataOrigin() + ROUTES_ROOT + encodeURIComponent(entry.file), { signal: signal ?? null });
  if (!resp.ok) throw new Error(`Route file unavailable (${resp.status})`);
  return parseGpx(await resp.text());
}
