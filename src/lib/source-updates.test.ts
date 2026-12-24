import { describe,it,expect } from 'vitest';
import { applySourceUpdates, mergeConfirmed, sameEvent } from './source-updates';
import { UCI_2027_RACES } from './uci-2027';
import ffcFeed from '../../scripts/source-sync/data/fixtures/ffc/expected-feed.json';
import { getRaceLevel } from './race-level';
import type { U19Race } from './u19-data';
const race = UCI_2027_RACES[0]!;
const mergeConfirmed2027 = (races: U19Race[], feed: unknown) => mergeConfirmed(races, feed, 2027);
const payload = (fields: Record<string,unknown>) => ({schemaVersion:1,races:{[race.id]:{fields,updatedAt:'2026-10-28T05:00:00Z',sourceUrl:race.sourceUrl,adapter:'uci-competition-v1'}}});
describe('verified source overlays',()=>{
 it('updates exact IDs without adding duplicates or mutating the snapshot',()=>{
  const result=applySourceUpdates([race],payload({date:'2027-03-01',enddate:'2027-03-01'}));
  expect(result).toHaveLength(1);expect(result[0]!.id).toBe(race.id);expect(result[0]!.date).toBe('2027-03-01');expect(race.date).toBe('2027-02-28');
 });
 it('keeps original data when the feed fails or is malformed',()=>{
  for(const data of [null,{},payload({id:'other'}),payload({date:'2028-03-01',enddate:'2028-03-01'}),payload({date:'2027-02-30'}),payload({lat:999})])expect(applySourceUpdates([race],data)[0]).toEqual(race);
 });
 it('uses live official classifications ahead of the frozen workbook',()=>{
  const result=applySourceUpdates([race],payload({liveLevel:'national'}));expect(getRaceLevel(result[0]!).level).toBe('national');
 });
 it('accepts cancellation but never deletes an event',()=>{
  const result=applySourceUpdates([race],payload({state:'cancelled'}));expect(result).toHaveLength(1);expect(result[0]!.state).toBe('cancelled');
 });
});

describe('one record per real event',()=>{
 const uci=(id:string)=>UCI_2027_RACES.find(r=>r.id===id)!;
 const ffc=(name:string,date:string,sex='M')=>({...uci('uci-2027-79986'),id:'confirmed-2027-'+'a'.repeat(20),name,date,enddate:date,sex});
 it('recognises federation spellings of a UCI race',()=>{
  expect(sameEvent(uci('uci-2027-79986'),ffc('CHRONO DES NATIONS LES HERBIERS VENDÉE (JUNIORS)','2027-10-17'))).toBe(true);
  expect(sameEvent(uci('uci-2027-81041'),ffc('LA BERNAUDEAU JUNIORS','2027-03-21'))).toBe(true);
  expect(sameEvent(uci('uci-2027-80032'),ffc('GRAND PRIX DE PLOUAY JUNIORS','2027-08-20'))).toBe(true);
 });
 it('keeps different events, dates and categories apart',()=>{
  expect(sameEvent(uci('uci-2027-79986'),ffc('CHRONO DES NATIONS LES HERBIERS VENDÉE (WJ)','2027-10-17','Ž'))).toBe(false);
  expect(sameEvent(uci('uci-2027-79986'),ffc('Chrono des Nations','2027-10-18'))).toBe(false);
  expect(sameEvent(uci('uci-2027-80032'),ffc('Grand Prix de Lorient Juniors','2027-08-20'))).toBe(false);
 });
 it('never takes a French open race for the junior race of the same organiser',()=>{
  const open=(name:string,number:string,date='2027-10-17')=>({...ffc(name,date),openRace:1,officialEventId:'FR-FFC-'+number});
  const junior={...ffc('TOUR DU PAYS VOIRONNAIS U19','2027-05-15'),officialEventId:'FR-FFC-1'};
  expect(sameEvent(junior,open('TOUR DU PAYS VOIRONNAIS OPEN 3 ACCESS 1/2','2','2027-05-15'))).toBe(false);
  expect(sameEvent(uci('uci-2027-79986'),open('CHRONO DES NATIONS OPEN','3'))).toBe(false);
  expect(sameEvent(open('PRIX DE LA VILLE','4'),open('PRIX DE LA VILLE - Open 2/3','5'))).toBe(false);
  expect(sameEvent(open('PRIX DE LA VILLE','4'),open('PRIX DE LA VILLE - Open 2/3','4'))).toBe(true);
 });
 it('does not add a federation duplicate of a bundled UCI race',()=>{
  const dup=ffc('CHRONO DES NATIONS LES HERBIERS VENDÉE (JUNIORS)','2027-10-17');
  const feed={schemaVersion:1,confirmed2027:{[dup.id]:{...dup,source2026Id:'',sourceUpdatedAt:'2026-11-01T00:00:00Z'}}};
  expect(mergeConfirmed2027(UCI_2027_RACES,feed)).toHaveLength(UCI_2027_RACES.length);
 });
});

describe('confirmed 2027 editions',()=>{
 it('adds an edition once and retains the 2026 record',()=>{
  const old={...race,id:'old-id',date:'2026-02-28',enddate:'2026-02-28'};
  const fresh={...race,id:'confirmed-2027-1234567890abcdef1234',source2026Id:old.id,sourceUpdatedAt:'2026-11-01T00:00:00Z'};
  const feed={schemaVersion:1,confirmed2027:{[fresh.id]:fresh}};
  const result=mergeConfirmed2027([old],feed);
  expect(result).toHaveLength(2);expect(result[0]).toEqual(old);
  expect(mergeConfirmed2027(result,feed)).toHaveLength(2);
  expect(mergeConfirmed2027([race],feed)).toHaveLength(1);
 });
 it('rejects missing, invalid or wrong-year dates',()=>{
  const fresh={...race,id:'confirmed-2027-1234567890abcdef1234',source2026Id:'old-id',sourceUpdatedAt:'2026-11-01T00:00:00Z'};
  for(const patch of [{date:''},{date:'2026-02-28'},{enddate:'2027-02-30'},{lat:1000}]) {
   expect(mergeConfirmed2027([],{schemaVersion:1,confirmed2027:{[fresh.id]:{...fresh,...patch}}})).toHaveLength(0);
  }
 });
 it('accepts the women junior record of a competition with both junior fields',()=>{
  const women={...race,id:'uci-2027-80539-wj',sex:'U19W',source2026Id:'',sourceUpdatedAt:'2026-12-16T00:00:00Z'};
  const feed={schemaVersion:1,confirmed2027:{[women.id]:women}};
  expect(mergeConfirmed2027([race],feed).map(r=>r.id)).toEqual([race.id,women.id]);
  expect(mergeConfirmed2027([],{schemaVersion:1,confirmed2027:{'uci-2027-80539-xx':{...women,id:'uci-2027-80539-xx'}}})).toHaveLength(0);
 });
 it('keeps the open-race label and rejects other values',()=>{
  const open={...race,id:'confirmed-2027-1234567890abcdef1234',openRace:1,source2026Id:'',sourceUpdatedAt:'2026-12-16T00:00:00Z'};
  expect(mergeConfirmed2027([],{schemaVersion:1,confirmed2027:{[open.id]:open}})[0]!.openRace).toBe(1);
  expect(mergeConfirmed2027([],{schemaVersion:1,confirmed2027:{[open.id]:{...open,openRace:'yes'}}})).toHaveLength(0);
  expect(mergeConfirmed2027([],{schemaVersion:1,confirmed2027:{[open.id]:{...open,openRace:2}}})[0]!.openRace).toBe(2);
  expect(mergeConfirmed2027([],{schemaVersion:1,confirmed2027:{[open.id]:{...open,openRace:3}}})).toHaveLength(0);
 });
});

describe('a later season',()=>{
 const last={...race,id:'confirmed-2027-1234567890abcdef1234',source2026Id:'old-id',sourceUpdatedAt:'2026-11-01T00:00:00Z'};
 const next={...last,id:'confirmed-2028-1234567890abcdef1234',date:'2028-02-27',enddate:'2028-02-27',source2026Id:last.id,sourceUpdatedAt:'2027-11-05T00:00:00Z'};
 const feed={schemaVersion:1,confirmed2027:{[last.id]:last},confirmed2028:{[next.id]:next}};
 it('reads only its own table and keeps the race of the season before',()=>{
  expect(mergeConfirmed([],feed,2028).map(r=>r.id)).toEqual([next.id]);
  expect(mergeConfirmed([],feed,2027).map(r=>r.id)).toEqual([last.id]);
  expect(mergeConfirmed(mergeConfirmed([],feed,2027),feed,2028).map(r=>r.id)).toEqual([last.id,next.id]);
  expect(mergeConfirmed([],feed,2029)).toEqual([]);
 });
 it('never shows a race of last year in the new season',()=>{
  for(const patch of [{date:'2027-02-28',enddate:'2027-02-28'},{enddate:'2029-01-01'},{id:last.id}])
   expect(mergeConfirmed([],{schemaVersion:1,confirmed2028:{[next.id]:{...next,...patch}}},2028)).toEqual([]);
  expect(mergeConfirmed([],{schemaVersion:1,confirmed2028:{[last.id]:last}},2028)).toEqual([]);
 });
});

// Produced by the Python reader from two real FFC event fragments.
it('accepts new FFC races without a 2026 ancestor through the existing live feed',()=>{
 const result=mergeConfirmed2027([],ffcFeed);
 expect(result).toHaveLength(2);
 expect(result.map(r=>r.date).sort()).toEqual(['2027-03-06','2027-03-07']);
 expect(result.every(r=>r.source2026Id==='' && r.lat===null)).toBe(true);
 expect(mergeConfirmed2027(result,ffcFeed)).toHaveLength(2);
});
