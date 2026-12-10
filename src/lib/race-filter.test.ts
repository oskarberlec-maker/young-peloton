import { describe,it,expect } from 'vitest';
import { DEFAULT_FILTERS,overlap,filterRaces,paginate,parseRaceFilters } from './race-filter';
import { racesToIcs } from './race-calendar';
import { englishCategory } from './u19-english';
import type { U19Race } from './u19-data';
const make=(patch:Partial<U19Race>={})=>({
 id:'1',name:'Junior Stage Race',date:'2026-02-21',enddate:'2026-04-12',state:'active',duplicate:0,
 sex:'M',countryCode:'SI',country:'Slovenia',place:'Ljubljana',region:'',type:'Etapna dirka',bucket:'confirmed',
 sourceUrl:'https://example.com/race',confirmation:'',status:'',proofUrl:'',resultUrl:'',
 roadUnconfirmed:0,lat:null,lon:null,precision:'town',...patch,
} as U19Race);
describe('race filtering',()=>{
 it('includes multi-day events overlapping a chosen date range',()=>expect(overlap(make(),'2026-03-10','2026-03-12')).toBe(true));
 it('excludes non-overlapping events',()=>expect(overlap(make(),'2026-05-01','2026-05-03')).toBe(false));
 it('does not include cancelled races by default',()=>expect(filterRaces([make({state:'cancelled'})],DEFAULT_FILTERS,'2026-01-01')).toHaveLength(0));
 it('includes spanning events in March',()=>expect(filterRaces([make()],{...DEFAULT_FILTERS,month:3},'2026-01-01')).toHaveLength(1));
 it('allows explicit 2027 selection without implying data exists',()=>expect(parseRaceFilters(new URLSearchParams('year=2027')).year).toBe(2027));
 it('matches reader categories U19M/U19W like bundled M/Ž',()=>{
  const races=[make({id:'a',sex:'M'}),make({id:'b',sex:'U19M'}),make({id:'c',sex:'Ž'}),make({id:'d',sex:'U19W'}),make({id:'e',sex:'M/Ž'})];
  const ids=(category:string)=>filterRaces(races,{...DEFAULT_FILTERS,category},'2026-01-01').map(r=>r.id);
  expect(ids('men')).toEqual(['a','b','e']);
  expect(ids('women')).toEqual(['c','d','e']);
 });
 it('labels reader categories in English',()=>{
  expect(englishCategory('U19W')).toBe('Women');
  expect(englishCategory('U19M')).toBe('Men');
 });
 it('safely bounds pagination',()=>expect(paginate([1,2,3],99,2)).toMatchObject({page:2,pages:2,total:3,rows:[3]}));
});
describe('calendar export',()=>it('uses exclusive end date for multi-day all-day events',()=>{
 const result=racesToIcs([make()]);expect(result).toContain('DTSTART;VALUE=DATE:20260221');
 expect(result).toContain('DTEND;VALUE=DATE:20260413');
}));
