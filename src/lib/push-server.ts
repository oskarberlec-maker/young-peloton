import { del, get, list, put } from '@vercel/blob';
import { buildPushPayload, type PushSubscription as WebPushSubscription } from '@block65/webcrypto-web-push';
import { ARCHIVE_SEASON, confirmedEditions, earlierEditions, seasonOf, seasonOfId } from './season';
import { UCI_2027_RACES } from './uci-2027';

export type StoredSubscription = {
  subscription: WebPushSubscription;
  createdAt: string;
  updatedAt: string;
  sent: string[];
  saved2026Hashes: string[];
  /** Fingerprints of every saved race ID (all seasons); absent on older subscriptions. */
  savedRaceHashes?: string[];
};

const PREFIX = 'push/v1/subscriptions/';
const blobToken = () => process.env['BLOB_READ_WRITE_TOKEN'] || '';
export const pushConfigured = () => Boolean(blobToken() && process.env['VAPID_PUBLIC_KEY'] && process.env['VAPID_PRIVATE_KEY']);
const bodyHeaders = { 'Content-Type':'application/json', 'Cache-Control':'no-store' };

export function validSaved2026(input: unknown): string[] | null {
  if (!Array.isArray(input) || input.length > 500 || input.some(id =>
    typeof id !== 'string' || id.length < 2 || id.length > 160 ||
    /[<>\\/\u0000-\u001f]/.test(id) || seasonOfId(id) !== ARCHIVE_SEASON)) return null;
  return [...new Set(input as string[])];
}

/** Every saved race ID, including later editions, for date-change and cancellation alerts. */
export function validSavedRaces(input: unknown): string[] | null {
  if (input === undefined) return [];
  if (!Array.isArray(input) || input.length > 500 || input.some(id =>
    typeof id !== 'string' || id.length < 2 || id.length > 160 ||
    /[<>\\/\u0000-\u001f]/.test(id))) return null;
  return [...new Set(input as string[])];
}

export function jsonResponse(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {status, headers:bodyHeaders});
}
export function validSameOrigin(request: Request) {
  const origin = request.headers.get('origin');
  return origin !== null && origin === new URL(request.url).origin;
}

const pushHosts = (hostname: string) =>
  hostname === 'fcm.googleapis.com' ||
  hostname === 'updates.push.services.mozilla.com' ||
  hostname === 'web.push.apple.com' ||
  hostname.endsWith('.push.apple.com') ||
  hostname.endsWith('.notify.windows.com') ||
  hostname === 'notify.windows.com';

export function validateSubscription(input: unknown): WebPushSubscription | null {
  if (!input || typeof input !== 'object') return null;
  const s = input as Record<string,unknown>;
  if (typeof s['endpoint'] !== 'string' || s['endpoint'].length > 2500) return null;
  let url: URL;
  try { url = new URL(s['endpoint']); } catch { return null; }
  if (url.protocol !== 'https:' || !pushHosts(url.hostname) || url.username || url.password || url.port) return null;
  const keys = s['keys'];
  if (!keys || typeof keys !== 'object') return null;
  const k = keys as Record<string, unknown>;
  if (typeof k['p256dh'] !== 'string' || !/^[A-Za-z0-9_-]{80,100}$/.test(k['p256dh']) ||
      typeof k['auth'] !== 'string' || !/^[A-Za-z0-9_-]{16,44}$/.test(k['auth'])) return null;
  return {endpoint:url.toString(),expirationTime:null,keys:{p256dh:k['p256dh'],auth:k['auth']}};
}
async function keyPath(endpoint: string) {
  const data = new TextEncoder().encode(endpoint);
  const digest = await crypto.subtle.digest('SHA-256', data);
  return PREFIX + Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2,'0')).join('') + '.json';
}
async function readAt(path: string): Promise<StoredSubscription | null> {
  const result = await get(path, {access:'private',token:blobToken(),useCache:false});
  if (!result || result.statusCode !== 200 || !result.stream) return null;
  try {
    const obj = await new Response(result.stream).json() as StoredSubscription;
    if (!validateSubscription(obj.subscription) || !Array.isArray(obj.sent) || typeof obj.createdAt !== 'string' ||
        !Array.isArray(obj.saved2026Hashes) || obj.saved2026Hashes.some(x => typeof x!=='string' || !/^[0-9a-f]{64}$/.test(x)) ||
        (obj.savedRaceHashes !== undefined && (!Array.isArray(obj.savedRaceHashes) ||
          obj.savedRaceHashes.some(x => typeof x!=='string' || !/^[0-9a-f]{64}$/.test(x))))) return null;
    return obj;
  } catch { return null; }
}
async function writeAt(path: string, entry: StoredSubscription) {
  await put(path, JSON.stringify(entry), {
    access:'private', allowOverwrite:true, addRandomSuffix:false,
    contentType:'application/json', token:blobToken(),
    cacheControlMaxAge:60,
  });
}
async function hash2026Id(id: string): Promise<string> {
  const secret=process.env['VAPID_PRIVATE_KEY'];
  if (!secret) throw new Error('Push secret is not configured');
  const key=await crypto.subtle.importKey('raw',new TextEncoder().encode(secret),
    {name:'HMAC',hash:'SHA-256'},false,['sign']);
  const signed=await crypto.subtle.sign('HMAC',key,new TextEncoder().encode(id));
  return Array.from(new Uint8Array(signed),x=>x.toString(16).padStart(2,'0')).join('');
}
export async function saveSubscription(subscription: WebPushSubscription, saved2026Ids: string[], savedRaceIds: string[] = []) {
  const path = await keyPath(subscription.endpoint);
  const old = await readAt(path);
  const now = new Date().toISOString();
  await writeAt(path, {
    subscription,
    createdAt:old?.createdAt||now,updatedAt:now,
    sent:old?.sent||[],
    saved2026Hashes:await Promise.all(saved2026Ids.map(hash2026Id)),
    savedRaceHashes:await Promise.all(savedRaceIds.map(hash2026Id)),
  });
}
export async function removeSubscription(endpoint: string) {
  await del(await keyPath(endpoint), {token:blobToken()});
}
export async function listSubscriptions(): Promise<{path:string;entry:StoredSubscription}[]> {
  const results: {path:string;entry:StoredSubscription}[] = [];
  let cursor: string | undefined;
  for(let page=0;page<2;page++) {
    const data = await list({prefix:PREFIX,limit:1000,...(cursor ? {cursor} : {}),token:blobToken()});
    for(const blob of data.blobs) {
      const entry=await readAt(blob.pathname);
      if(entry)results.push({path:blob.pathname,entry});
    }
    if(!data.hasMore || !data.cursor)break;
    cursor=data.cursor;
  }
  return results;
}
export async function saveUpdatedSubscription(path: string, entry: StoredSubscription) {
  await writeAt(path, entry);
}

export type PublishedConfirmation = {
  id:string; source2026Id:string; name:string; date:string; enddate:string;
  at:string;
  /** Every known earlier edition: whoever saved the 2026 race also hears about 2028. */
  earlierIds:string[];
};
type Editions = Record<string,Record<string,unknown>|undefined>;
/** Newly published editions of known races, in every season of the feed. */
export function extractNewConfirmations(history: unknown, published: unknown): PublishedConfirmation[] {
  if (!history || typeof history !== 'object' || !published || typeof published !== 'object') return [];
  const h = history as {changes?:unknown};
  const editions = confirmedEditions(published) as Editions | null;
  if (!Array.isArray(h.changes) || !editions) return [];
  const found=new Map<string,PublishedConfirmation>();
  for(const item of h.changes) {
    if (!item || typeof item !== 'object')continue;
    const r=item as Record<string,unknown>;
    const after=r['after'] as Record<string,unknown>|null;
    if (r['before'] !== null || !after || typeof after !== 'object')continue;
    const id=r['raceId'];
    if (typeof id !== 'string' || typeof r['at'] !== 'string' || !Number.isFinite(Date.parse(r['at'])))continue;
    const current=editions[id];
    if (!current || typeof current['source2026Id'] !== 'string' || !current['source2026Id'])continue;
    const date=current['date'],enddate=current['enddate'],name=current['name'];
    if (!isoDate(date) || !isoDate(enddate) ||
      typeof name!=='string'|| !name || !/^https:\/\//.test(String(current['sourceUrl']||'')))continue;
    found.set(id,{id,source2026Id:current['source2026Id'],name:name.slice(0,160),
      date,enddate,at:r['at'],earlierIds:earlierEditions(editions,id)});
  }
  return [...found.values()].sort((a,b)=>a.at.localeCompare(b.at));
}
/** A verified date change or cancellation of a saved upcoming race. */
export type SavedRaceChange = {
  kind:'change'; id:string; raceId:string; name:string; date:string; enddate:string;
  cancelled:boolean; at:string;
};
export type PushEvent = PublishedConfirmation | SavedRaceChange;
const isChange = (event: PushEvent): event is SavedRaceChange => 'kind' in event && event.kind === 'change';
const isoDate = (value: unknown): value is string => typeof value === 'string' && /^\d{4}-\d\d-\d\d$/.test(value);

/** Date changes and cancellations of races that are still published and not yet over; the archive never changes. */
export function extractSavedRaceChanges(history: unknown, published: unknown, today: string): SavedRaceChange[] {
  if (!history || typeof history !== 'object' || !published || typeof published !== 'object') return [];
  const h = history as {changes?:unknown};
  const p = published as {races?:Record<string,{fields?:Record<string,unknown>}>};
  if (!Array.isArray(h.changes) || !p.races || typeof p.races !== 'object') return [];
  const bundled = new Map<string,Record<string,unknown>>(UCI_2027_RACES.map(r => [r.id, r as unknown as Record<string,unknown>] as [string, Record<string,unknown>]));
  const editions = confirmedEditions(published) as Editions | null;
  const found = new Map<string,SavedRaceChange>();
  for (const item of h.changes) {
    if (!item || typeof item !== 'object') continue;
    const r = item as Record<string,unknown>;
    const before = r['before'], after = r['after'] as Record<string,unknown> | null, raceId = r['raceId'], at = r['at'];
    if (!before || typeof before !== 'object' || !after || typeof after !== 'object') continue;
    if (typeof raceId !== 'string' || typeof at !== 'string' || !Number.isFinite(Date.parse(at))) continue;
    // Only announce what is still published: a later rollback removes the override.
    const current = p.races[raceId]?.fields;
    if (!current || typeof current !== 'object') continue;
    const base = bundled.get(raceId) ?? editions?.[raceId];
    const name = base?.['name'];
    const date = isoDate(current['date']) ? current['date'] : base?.['date'];
    const enddate = isoDate(current['enddate']) ? current['enddate'] : (base?.['enddate'] ?? date);
    if (typeof name !== 'string' || !name || !isoDate(date) || !isoDate(enddate) || seasonOf({date}) === ARCHIVE_SEASON) continue;
    const cancelled = after['state'] === 'cancelled' && current['state'] === 'cancelled';
    const dateChanged = isoDate(after['date']) || isoDate(after['enddate']);
    if ((!cancelled && !dateChanged) || enddate < today) continue;
    const id = raceId + '@' + at;
    found.set(id, {kind:'change', id, raceId, name:name.slice(0,160), date, enddate, cancelled, at});
  }
  return [...found.values()].sort((a,b)=>a.at.localeCompare(b.at));
}

export async function pendingForSubscription<T extends PushEvent>(entry: StoredSubscription, events: T[]): Promise<T[]> {
  const sent=new Set(entry.sent);
  const since=Date.parse(entry.createdAt);
  const watched=new Set([...(entry.saved2026Hashes || []), ...(entry.savedRaceHashes || [])]);
  const result: T[]=[];
  for(const event of events) {
    if (Date.parse(event.at)<=since || sent.has(event.id)) continue;
    for (const id of isChange(event) ? [event.raceId] : (event as PublishedConfirmation).earlierIds) {
      if (watched.has(await hash2026Id(id))) { result.push(event); break; }
    }
  }
  return result;
}

export function pushMessage(event: PushEvent) {
  const range = event.date + (event.enddate !== event.date ? ' to ' + event.enddate : '');
  const season = seasonOf(event);
  if (!isChange(event)) return {type:`confirmed-${season}`, title:`Young Peloton: ${season} date confirmed`,
    body:event.name+' — '+range, raceId:event.id, source2026Id:event.source2026Id};
  return {type:'race-change', raceId:event.raceId,
    title:event.cancelled ? 'Young Peloton: saved race cancelled' : 'Young Peloton: saved race date changed',
    body:event.cancelled ? event.name+' is now marked cancelled by its official source.' : event.name+' — new date '+range};
}

export async function deliverOne(subscription: WebPushSubscription, event: PushEvent) {
  const vapid={
    subject: process.env['VAPID_SUBJECT'] || 'https://www.youngpeloton.eu',
    publicKey:process.env['VAPID_PUBLIC_KEY'] || '',
    privateKey:process.env['VAPID_PRIVATE_KEY'] || '',
  };
  const url='/race/'+encodeURIComponent(isChange(event) ? event.raceId : event.id);
  const payload=await buildPushPayload({
    data:JSON.stringify({...pushMessage(event),url}),
    options:{ttl:86400},
  },subscription,vapid);
  return fetch(subscription.endpoint,payload);
}
