import { correctDiscipline } from './discipline-corrections';
import { applySourceUpdates, loadSourceUpdates, mergeConfirmed } from './source-updates';
import { ARCHIVE_SEASON, FIRST_SEASON, seasonOfId, seasons } from './season';
import { UCI_2027_RACES } from './uci-2027';
import { applyExcelRaceLevels } from './race-level-data';
import { applyLatestExcelRaceLevels } from './excel-rank-apply';
import type { ExcelLevelSymbol } from './race-level-data';
import { dataOrigin } from './site';

/** European U19 2026 race archive (user-supplied source ZIP dated 2026-10-23).
 * Each row is an original record; 'merged' and duplicate rows remain auditable but
 * are not treated as distinct races in the default list or on the map.
 */
export type U19Race = {
  id: string; date: string; enddate: string; name: string; place: string;
  countryCode: string; country: string; sex: string; type: string;
  confirmation: string; status: string; sourceUrl: string; proofUrl: string;
  resultUrl: string; bucket: string; state: string;
  lat: number | null; lon: number | null; precision: string;
  region: string; roadUnconfirmed: number; duplicate: number;
  /** Imported 2026 Excel tier; not part of the original archive row data. */
  levelSymbol?: ExcelLevelSymbol;
  liveLevel?: 'uci' | 'national' | 'regional';
  /** ID of the previous edition (a 2026 race for 2027, a 2027 race for 2028, …). */
  source2026Id?: string; uciClass?: string; sourceUpdatedAt?: string; updateSourceUrl?: string;
  /** 1 when U19 riders start together with other categories (an open race anyone licensed can enter). */
  openRace?: number;
  /** Number the national federation gave the event, e.g. "FR-FFC-C4138003034". */
  officialEventId?: string;
};
export type RaceManifest = {
  year: number; asOf: string; sourceMeta: { total: number; cancelled: number; complete: boolean };
  rawEuropeanRecords: number; uniqueVisibleRecords: number;
  mergedRecords: number; semanticDuplicateRecords: number; missingDates: number;
  allHaveSource: boolean; fields: (keyof U19Race)[]; parts: string[];
  sourceMap?: { method: string; sources: { name: string; url: string }[] };
};
const ROOT = '/data/2026/';
const dataUrl = (path: string) => dataOrigin() + path;
export const visibleRace = (r: U19Race) => r.state !== 'merged' && !r.duplicate && r.type !== 'Running';
export const safeUrl = (url?: string) => typeof url === 'string' && /^https?:\/\//i.test(url) ? url : '';
export const countryLabel = (code: string, fallback: string, locale = 'en') => {
  if (code === 'XK') return 'Kosovo';
  try { return new Intl.DisplayNames([locale], { type: 'region' }).of(code) || fallback; }
  catch { return fallback || code; }
};
export const niceDate = (date?: string, locale = 'en-GB', unconfirmed = 'Date unconfirmed') => {
  if (!date || !/^\d{4}-\d{2}-\d{2}$/.test(date)) return unconfirmed;
  const d = new Date(`${date}T12:00:00Z`);
  return Number.isNaN(d.getTime()) ? unconfirmed : new Intl.DateTimeFormat(locale, {day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(d);
};
async function loadArchive(onProgress?: (loaded: number,total: number) => void, signal?: AbortSignal): Promise<{ manifest: RaceManifest, races: U19Race[] }> {
  const m = await fetch(dataUrl(ROOT + 'manifest.json'), {signal: signal ?? null});
  if (!m.ok) throw new Error(`Failed to load race manifest (${m.status})`);
  const manifest: RaceManifest = await m.json();
  const races: U19Race[] = [];
  // Six concurrent downloads keep loading quick without a large burst on mobile.
  // Retry transient failures, but never silently display an incomplete archive.
  const workerCount = Math.min(6, manifest.parts.length);
  const getPart = async (part: string): Promise<unknown[][]> => {
    let lastError: unknown;
    for (let attempt = 0; attempt < 3; attempt++) {
      if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
      try {
        const resp = await fetch(dataUrl(ROOT + part), { signal: signal ?? null });
        if (!resp.ok) throw new Error(`Failed to load ${part} (${resp.status})`);
        return await resp.json();
      } catch (error) {
        if (signal?.aborted) throw error;
        lastError = error;
        if (attempt < 2) await new Promise(resolve => setTimeout(resolve, 250 * (attempt + 1)));
      }
    }
    throw lastError;
  };
  let next = 0, loaded = 0;
  await Promise.all(Array.from({length:workerCount}, async () => {
    while (next < manifest.parts.length) {
      const i = next++;
      const rows = await getPart(manifest.parts[i]!);
      for (const row of rows) {
        const race = {} as U19Race;
        manifest.fields.forEach((field,j) => { (race as unknown as Record<string, unknown>)[field] = row[j]; });
        races.push(race);
      }
      onProgress?.(++loaded,manifest.parts.length);
    }
  }));
  // Sorting also makes chunk fetch completion order irrelevant.
  races.sort((a,b) => (a.date || '9999').localeCompare(b.date || '9999') || a.name.localeCompare(b.name) || a.id.localeCompare(b.id));
  if (races.length !== manifest.rawEuropeanRecords) throw new Error(`Incomplete archive: ${races.length} / ${manifest.rawEuropeanRecords} rows`);
  if (new Set(races.map(r=>r.id)).size !== races.length) throw new Error('Duplicate source IDs detected');
  if (races.filter(visibleRace).length !== manifest.uniqueVisibleRecords) throw new Error('Deduplication checksum mismatch');
  if (races.some(r=>!safeUrl(r.sourceUrl))) throw new Error('Missing or unsafe source URL');
  // Assign each workbook rank to its exact race ID; checksum prevents misaligned imports.
  applyExcelRaceLevels(races);
  applyLatestExcelRaceLevels(races);
  return {manifest,races};
}
let archivePromise: ReturnType<typeof loadArchive> | undefined;
function archive(onProgress?: (loaded:number,total:number)=>void) {
  if (!archivePromise) archivePromise = loadArchive(onProgress).catch(error=>{archivePromise=undefined;throw error;});
  return archivePromise;
}
const seasonManifest = (season: number, races: U19Race[]): RaceManifest => ({year:season,asOf:season===FIRST_SEASON?'2026-10-28':'',sourceMeta:{total:races.length,cancelled:races.filter(r=>r.state==='cancelled').length,complete:false},rawEuropeanRecords:races.length,uniqueVisibleRecords:races.filter(visibleRace).length,mergedRecords:0,semanticDuplicateRecords:0,missingDates:0,allHaveSource:true,fields:[],parts:[]});
/** Only the first season has a UCI calendar in the site; the daily reader publishes all later ones. */
const bundledRaces = (season: number) => season===FIRST_SEASON ? UCI_2027_RACES : [];
/** The bundled UCI calendar of a season, available synchronously (server render and first paint). */
export function bundledSeason(season: number): {manifest:RaceManifest;races:U19Race[]} {
  const races=bundledRaces(season).map(r=>correctDiscipline({...r}));
  return {races,manifest:seasonManifest(season,races)};
}
/** One season, or the archive with every later season when no year is given. */
export async function loadU19Races(onProgress?: (loaded:number,total:number)=>void, signal?:AbortSignal, year?:number):Promise<{manifest:RaceManifest;races:U19Race[]}> {
  const updates=loadSourceUpdates(signal);
  const published=year===undefined?seasons().filter(s=>s!==ARCHIVE_SEASON).reverse():year===ARCHIVE_SEASON?[]:[year];
  let base: U19Race[]=published.flatMap(bundledRaces);
  let manifest: RaceManifest|undefined;
  if(year===undefined || year===ARCHIVE_SEASON) {
    const data=await archive(onProgress);
    manifest=data.manifest;
    base=[...data.races,...base];
  }
  if(signal?.aborted)throw new DOMException('Aborted','AbortError');
  const payload=await updates;
  // Duplicate detection needs the current (updated) dates, so updates are applied
  // before merging new editions and again for any override of a merged edition.
  let races=applySourceUpdates(base,payload);
  if(published.length) races=applySourceUpdates(published.reduce((list,season)=>mergeConfirmed(list,payload,season),races),payload);
  races=races.map(r=>correctDiscipline({...r}));
  if(published.includes(FIRST_SEASON)){
    try{
      const response=await fetch(dataUrl('/data/2027/edition-links.json'),{signal:signal??null});
      if(response.ok){
        const links=await response.json() as Record<string,string>;
        races=races.map(r=>{
          const previousId = links[r.id];
          return !r.source2026Id && typeof previousId === 'string'
            ? {...r,source2026Id:previousId}:r;
        });
      }
    }catch{ /* Links add convenience; never hide race dates when unavailable. */ }
  }
  manifest=manifest?{...manifest,uniqueVisibleRecords:races.filter(visibleRace).length}:seasonManifest(published[0]!,races);
  races.sort((a,b)=>(a.date||'9999').localeCompare(b.date||'9999')||a.name.localeCompare(b.name)||a.id.localeCompare(b.id));
  return {manifest,races};
}

/** A detail page needs one lookup shard and one archive part, never all 54. */
export async function loadU19Race(id:string, signal?:AbortSignal):Promise<U19Race|null> {
  const season=seasonOfId(id);
  if(season!==ARCHIVE_SEASON) {
    const {races}=await loadU19Races(undefined,signal,season);
    return races.find(r=>r.id===id)||null;
  }
  const updates=loadSourceUpdates(signal);
  if(archivePromise) {
    const data=await archivePromise;
    const race=data.races.find(r=>r.id===id);
    return race?applySourceUpdates([race],await updates).map(correctDiscipline)[0]||null:null;
  }
  const shard=Array.from(id).reduce((sum,c)=>sum+c.charCodeAt(0),0)%16;
  const fetchJson=async(path:string)=>{
    const response=await fetch(dataUrl(ROOT+path),{signal:signal??null});
    if(!response.ok)throw new Error(`Failed to load race data (${response.status})`);
    return response.json();
  };
  const [manifest,lookup]=await Promise.all([fetchJson('manifest.json'),fetchJson(`lookup-${shard}.json`)]) as [RaceManifest,Record<string,[number,ExcelLevelSymbol]>];
  const entry=lookup[id];
  if(!entry)return null;
  const part=manifest.parts[entry[0]];
  if(!part)throw new Error('Invalid race lookup');
  const rows=await fetchJson(part) as unknown[][];
  const row=rows.find(row=>row[manifest.fields.indexOf('id')]===id);
  if(!row)throw new Error('Race lookup does not match the archive');
  const race=Object.fromEntries(manifest.fields.map((field,i)=>[field,row[i]])) as U19Race;
  race.levelSymbol=entry[1];
  return applySourceUpdates([race],await updates).map(correctDiscipline)[0]||null;
}
