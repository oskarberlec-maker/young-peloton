import { useEffect, useMemo, useState, type CSSProperties } from 'react';
import { Bookmark, ChevronLeft, ChevronRight } from 'lucide-react';
import type { U19Race } from '@/lib/u19-data';
import { useLang } from '@/lib/i18n';
import { useT } from '@/lib/translate';
import { displayRaceName } from '@/lib/race-name';
import { RaceItinerary } from '@/components/RaceItinerary';
import { raceCount } from '@/lib/season-profile';

const pad = (n: number) => String(n).padStart(2, '0');
const firstOfMonth = (year:number,month:number) => `${year}-${pad(month)}-01`;
const lastOfMonth = (year:number,month:number) => `${year}-${pad(month)}-${pad(new Date(Date.UTC(year,month,0)).getUTCDate())}`;
const overlaps = (race:U19Race,date:string) =>
  race.date <= date && (race.enddate && race.enddate >= race.date ? race.enddate : race.date) >= date;

export function RaceMonthCalendar({ races, year, saved, onToggleSaved, returnTo }: {
  races: U19Race[];
  year: number;
  saved: string[];
  onToggleSaved: (id: string, year: number, race?: U19Race) => Promise<void>;
  returnTo?: string;
}) {
  const t = useT();
  const { lang, locale } = useLang();
  const MONTHS = useMemo(() => Array.from({ length: 12 }, (_, i) =>
    new Intl.DateTimeFormat(locale, { month: 'long', timeZone: 'UTC' }).format(new Date(Date.UTC(2027, i, 15)))
      .replace(/^\p{Ll}/u, c => c.toLocaleUpperCase(locale))), [locale]);
  // 1 March 2027 is a Monday.
  const WEEKDAYS = useMemo(() => Array.from({ length: 7 }, (_, i) =>
    new Intl.DateTimeFormat(locale, { weekday: 'short', timeZone: 'UTC' }).format(new Date(Date.UTC(2027, 2, 1 + i)))), [locale]);
  const [month,setMonth]=useState(1);
  const [selectedDay,setSelectedDay]=useState('');
  const [showAll,setShowAll]=useState(false);

  useEffect(()=>{
    const today=new Date();
    const currentMonth=today.getFullYear()===year?today.getMonth()+1:1;
    setMonth(currentMonth);
    setSelectedDay('');
    setShowAll(false);
  },[year]);

  const prefix=`${year}-${pad(month)}-`;
  const first=firstOfMonth(year,month),last=lastOfMonth(year,month);
  const firstWeekday=(new Date(Date.UTC(year,month-1,1)).getUTCDay()+6)%7;
  const daysInMonth=new Date(Date.UTC(year,month,0)).getUTCDate();
  const bookmarked=useMemo(()=>new Set(saved),[saved]);
  const dayMap=useMemo(()=>{
    const map=new Map<string,U19Race[]>();
    const relevant=races.filter(r=>r.date<=last && (r.enddate>=r.date?r.enddate:r.date)>=first);
    for(let day=1;day<=daysInMonth;day++){
      const date=prefix+pad(day);
      map.set(date,relevant.filter(r=>overlaps(r,date)));
    }
    return map;
  },[races,first,last,prefix,daysInMonth]);

  // In the current month highlight today; otherwise select the first day with a race.
  const today=new Date();
  const todayISO=today.getFullYear()+'-'+pad(today.getMonth()+1)+'-'+pad(today.getDate());
  const firstRaceDay=Array.from(dayMap).find(([,items])=>items.length>0)?.[0];
  const activeDay=selectedDay.startsWith(prefix)?selectedDay:
    todayISO.startsWith(prefix)?todayISO:(firstRaceDay||first);
  const selectedNumber=Number(activeDay.slice(8));
  const weekIndex=Math.floor((firstWeekday+selectedNumber-1)/7)*7;
  const weekDays=Array.from({length:7},(_,idx)=>{
    const day=weekIndex+idx-firstWeekday+1;
    return day>=1&&day<=daysInMonth?day:null;
  });
  const cells=Array.from({length:Math.ceil((firstWeekday+daysInMonth)/7)*7},(_,idx)=>{
    const day=idx-firstWeekday+1;
    return day>=1&&day<=daysInMonth?day:null;
  });
  const chosen=dayMap.get(activeDay)||[];
  const busiest=Math.max(1,...Array.from(dayMap.values(),items=>items.length));
  const visibleChosen=showAll?chosen:chosen.slice(0,10);
  const currentMonthTotal=races.filter(r=>r.date<=last && (r.enddate>=r.date?r.enddate:r.date)>=first).length;
  const savedMonthCount=races.filter(r=>bookmarked.has(r.id)&&r.date<=last&&(r.enddate>=r.date?r.enddate:r.date)>=first).length;
  const select=(iso:string)=>{setSelectedDay(iso);setShowAll(false);};
  const changeMonth=(next:number)=>{
    if(next<1||next>12)return;
    setMonth(next);setSelectedDay('');setShowAll(false);
  };
  const changeWeek=(direction:number)=>{
    const target=new Date(Date.UTC(year,month-1,selectedNumber));
    target.setUTCDate(target.getUTCDate()+direction*7);
    if(target.getUTCFullYear()!==year)return;
    setMonth(target.getUTCMonth()+1);
    setSelectedDay(target.toISOString().slice(0,10));
    setShowAll(false);
  };
  const renderDay=(day:number|null,key:string,compact:boolean)=>{
    if(!day)return <div key={key} aria-hidden="true" className="yp-cal-day pointer-events-none"/>;
    const iso=prefix+pad(day),events=dayMap.get(iso)||[];
    const savedEvents=events.filter(r=>bookmarked.has(r.id)).length;
    return <button key={iso} type="button" aria-pressed={iso===activeDay} className="yp-cal-day"
      style={{'--load':events.length/busiest} as CSSProperties}
      aria-label={t('{day} {month}: {n} races, {saved} saved',{day,month:MONTHS[month-1]!,n:events.length,saved:savedEvents})}
      onClick={()=>select(iso)}>
      <span className="yp-cal-number">{day}</span>
      {events.length>0&&<span className="yp-cal-count">{compact?events.length:raceCount(events.length,lang,locale)}</span>}
      {!compact&&events.length>0&&<span className="yp-cal-name">{displayRaceName(events[0]?.name)}</span>}
      {savedEvents>0&&<span className="yp-cal-saved"><Bookmark aria-hidden="true"/></span>}
    </button>;
  };
  const arrow=(direction:-1|1,label:string,disabled:boolean,onClick:()=>void)=>
    <button type="button" disabled={disabled} onClick={onClick} aria-label={label} className="yp-button !px-2.5">{direction<0?<ChevronLeft size={20}/>:<ChevronRight size={20}/>}</button>;

  return <section aria-label={t('Race calendar')} className="space-y-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h3 className="yp-heading">{MONTHS[month-1]} {year}</h3>
        <p className="mt-1 text-ink-soft">{t('{n} matching races · {saved} saved',{n:currentMonthTotal,saved:savedMonthCount})}</p>
      </div>
      <div className="flex items-center gap-2">
        {arrow(-1,t('Previous month'),month===1,()=>changeMonth(month-1))}
        <select aria-label={t('Calendar month')} value={month} onChange={e=>changeMonth(Number(e.target.value))} className="yp-field !w-auto font-semibold">
          {MONTHS.map((name,i)=><option key={name} value={i+1}>{name}</option>)}
        </select>
        {arrow(1,t('Next month'),month===12,()=>changeMonth(month+1))}
      </div>
    </div>
    <div className="sm:hidden">
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="font-semibold">{t('Select a day · Week {n}',{n:Math.floor((firstWeekday+selectedNumber-1)/7)+1})}</p>
        <div className="flex items-center gap-2">
          {arrow(-1,t('Previous week'),month===1&&selectedNumber<=7,()=>changeWeek(-1))}
          {arrow(1,t('Next week'),month===12&&selectedNumber>24,()=>changeWeek(1))}
        </div>
      </div>
      <div className="yp-cal"><div className="yp-cal-week">
        {WEEKDAYS.map((name,i)=><span key={i} className="yp-cal-head">{name}</span>)}
      </div><div className="yp-cal-week">{weekDays.map((day,i)=>renderDay(day,'week-'+i,true))}</div></div>
      <p className="mt-3 text-[.9375rem] text-ink-soft">{t('Browse weeks with the arrows, or choose a month above. Numbers show matching races; a yellow bookmark means a saved race.')}</p>
    </div>
    <div className="yp-cal hidden sm:block">
      <div className="yp-cal-week">{WEEKDAYS.map((day,i)=><div key={i} className="yp-cal-head">{day}</div>)}</div>
      {Array.from({length:cells.length/7},(_,week)=><div key={week} className="yp-cal-week">{cells.slice(week*7,week*7+7).map((day,i)=>renderDay(day,'cell-'+(week*7+i),false))}</div>)}
    </div>
    <div aria-live="polite" className="pt-4">
      <h4 className="yp-heading">{new Intl.DateTimeFormat(locale,{weekday:'long',day:'numeric',month:'long',timeZone:'UTC'}).format(new Date(Date.UTC(year,month-1,selectedNumber))).replace(/^\p{Ll}/u,c=>c.toLocaleUpperCase(locale))}</h4>
      <p className="mt-1 text-ink-soft">{chosen.length===1?t('1 matching race on this day'):t('{n} matching races on this day',{n:chosen.length})}</p>
      {chosen.length===0?<p className="yp-note mt-4">{t('No races match your filters on this day. Try another date or adjust filters above.')}</p>
        :<div className="mt-4 border-t-[3px] border-ink"><RaceItinerary months={false} races={visibleChosen} saved={saved} onToggle={r=>void onToggleSaved(r.id,year,r)} returnTo={returnTo}/></div>}
      {chosen.length>10&&<button type="button" onClick={()=>setShowAll(!showAll)} className="yp-button mt-5">
        {showAll?t('Show fewer races'):t('Show all {n} races',{n:chosen.length})}
      </button>}
    </div>
  </section>;
}
