import { countryLabel, type U19Race } from './u19-data';
import type { Lang } from './i18n';
import { racePlace, tr } from './translate';
import { displayRaceName } from './race-name';
const escape=(s:string)=>String(s||'').replace(/\\/g,'\\\\').replace(/\n/g,'\\n').replace(/,/g,'\\,').replace(/;/g,'\\;');
const icsDate=(date:string)=>/^\d{4}-\d\d-\d\d$/.test(date)?date.replace(/-/g,''):'';
const plusDay=(value:string)=>{const d=new Date(value+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+1);return d.toISOString().slice(0,10);};
export function racesToIcs(races:U19Race[],lang:Lang='en'):string {
  const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Young Peloton//U19 Racing Calendar//EN','CALSCALE:GREGORIAN','X-WR-CALNAME:Young Peloton races'];
  for(const r of races){const start=icsDate(r.date);if(!start)continue;
    const end=icsDate(plusDay(r.enddate&&r.enddate>=r.date?r.enddate:r.date));
    const source=/^https?:\/\//.test(r.sourceUrl)?r.sourceUrl:'';
    lines.push('BEGIN:VEVENT','UID:'+escape(r.id)+'@youngpeloton','DTSTART;VALUE=DATE:'+start,'DTEND;VALUE=DATE:'+end,
      'SUMMARY:'+escape(displayRaceName(r.name)),'LOCATION:'+escape([r.place?racePlace(r.place,lang):'',countryLabel(r.countryCode,r.country,lang)].filter(Boolean).join(', ')),
      'DESCRIPTION:'+escape(tr('Source: {url} | U19 eligibility must be verified with the organizer.',lang,{url:source})),
      ...(source?['URL:'+source]:[]),'END:VEVENT');
  }
  return [...lines,'END:VCALENDAR',''].join('\r\n');
}
export function downloadIcs(races:U19Race[],lang:Lang='en'):void {
  const url=URL.createObjectURL(new Blob([racesToIcs(races,lang)],{type:'text/calendar;charset=utf-8'}));
  const a=document.createElement('a');a.href=url;a.download='young-peloton-races.ics';document.body.appendChild(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),3000);
}
