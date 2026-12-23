import { createFileRoute } from '@tanstack/react-router';
import { SiteHeader } from '@/components/SiteHeader';
import { useEffect, useState } from 'react';
import { loadScanHistory, scanDay, type ScanRun } from '@/lib/scan-history';
import { langFromSearch, langLinks, useLang, validateLangSearch, withLang } from '@/lib/i18n';
import { tr, useT } from '@/lib/translate';
import { FIRST_SEASON } from '@/lib/season';
import { SITE_URL } from '@/lib/site';

export const Route = createFileRoute('/scans')({
  validateSearch: validateLangSearch,
  head: ({ match }) => {
    const lang = langFromSearch(match.search);
    return {
      meta: [
        { title: tr('Daily scan history — Young Peloton', lang) },
        { name: 'description', content: tr('Daily race source checks, verified updates and source coverage reports for Young Peloton.', lang) },
        { property: 'og:url', content: SITE_URL + '/scans' + (lang === 'en' ? '' : `?lang=${lang}`) },
      ],
      links: langLinks('/scans', lang),
    };
  },
  component: ScanHistory,
});

/** Readable names for the scanner's review categories (unknown ones are shown as written). */
const REVIEW_LABELS: Record<string, string> = {
  blocked_403: 'Access denied (HTTP 403)',
  date_conflict: 'Conflicting dates',
  deferred_host: 'Site deferred after repeated refusals',
  eligibility_unverified: 'U19 eligibility not yet verified',
  gone_redirect: 'Page moved or removed',
  host_parked: 'Parked domain',
  identity_conflict: 'Unclear which race the page describes',
  maybe_cancelled: 'Check whether the race is cancelled',
  needs_manual_review: 'Needs manual review',
  needs_reader_2027: 'No reader for this source yet',
  not_found_404: 'Page not found (404)',
  other_network_error: 'Other network error',
  pdf_2027_review: 'PDF with new-season information to review',
  timeout: 'Timed out',
  too_large: 'Response too large',
  unsupported_or_changed: 'Unsupported or changed page',
};

function ScanHistory(){
  const t = useT();
  const { lang, locale } = useLang();
  const [runs,setRuns]=useState<ScanRun[]>([]);
  const [loading,setLoading]=useState(true);
  const [archiveUnavailable,setArchiveUnavailable]=useState(false);
  const [day,setDay]=useState('');
  const [attempt,setAttempt]=useState(0);
  useEffect(()=>{
    const controller=new AbortController();setLoading(true);
    loadScanHistory(controller.signal).then(result=>{if(!controller.signal.aborted){setRuns(result.runs);setArchiveUnavailable(result.archiveUnavailable);setLoading(false);}});
    return ()=>controller.abort();
  },[attempt]);
  const count=(n:number|undefined)=>typeof n==='number'?n.toLocaleString(locale):t('Not recorded');
  const time=(at:string)=>new Intl.DateTimeFormat(locale,{timeZone:'Europe/Ljubljana',hour:'2-digit',minute:'2-digit',timeZoneName:'short'}).format(new Date(at));
  const days=[...new Set(runs.map(r=>scanDay(r.lastRunAt)))];
  const selected=days.includes(day)?day:days[0]||'';
  const daily=runs.filter(r=>scanDay(r.lastRunAt)===selected);
  const reviewLabel=(key:string)=>{const en=REVIEW_LABELS[key];return en?t(en):key.replaceAll('_',' ');};
  return <main className="min-h-screen bg-background text-foreground">
    <SiteHeader />
    <div className="mx-auto max-w-5xl space-y-7 px-5 py-10">
      <div><p className="text-xs font-bold uppercase tracking-widest text-sky-700">{t('Source monitoring')}</p><h1 className="mt-2 text-4xl font-bold">{t('Daily scan history')}</h1><p className="mt-3 text-slate-600">{t('See what each published source check found. Reports are grouped by day, with every published run kept when checks ran more than once.')}</p><p className="mt-2 text-sm text-slate-500">{t('Times use Europe/Ljubljana. Days without a published report are not listed. This is an archive, not a live progress indicator.')}</p></div>
      {loading?<p role="status">{t('Loading scan history…')}</p>:runs.length===0?<div role="alert" className="rounded-lg border p-5"><p>{t('Scan history could not be loaded. Race data is still available.')}</p><button onClick={()=>setAttempt(x=>x+1)} className="mt-3 underline">{t('Try again')}</button></div>:<>
        {archiveUnavailable&&<p role="status" className="rounded-lg bg-amber-50 p-4 text-sm text-amber-900">{t('Showing the bundled report archive and latest available report. The live history archive is currently unavailable.')}</p>}
        {Date.now()-Date.parse(runs[0]!.lastRunAt)>48*3600000&&<p role="status" className="text-amber-800">{t('The latest published report is more than 48 hours old.')}</p>}
        <div className="flex flex-wrap items-end justify-between gap-4"><label className="text-sm font-semibold">{t('Scan date')}<select value={selected} onChange={e=>setDay(e.target.value)} className="mt-2 block min-h-11 rounded-md border bg-white px-3 py-2">{days.map(d=><option key={d} value={d}>{d} · {t('{n} run(s)',{n:runs.filter(r=>scanDay(r.lastRunAt)===d).length})}</option>)}</select></label><p className="text-sm text-slate-600">{t('{runs} published runs · {days} days',{runs:runs.length,days:days.length})}</p></div>
        {daily.map((run,i)=><article key={run.lastRunAt} className="rounded-xl border border-slate-200 bg-white p-5 sm:p-7">
          <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="text-xl font-bold">{selected} · {time(run.lastRunAt)}</h2><span className={'rounded-full px-3 py-1 text-xs font-semibold '+(run.complete?'bg-emerald-50 text-emerald-800':'bg-amber-50 text-amber-900')}>{run.complete?t('Completed report'):t('Partial report')}</span></div>
          <dl className="mt-6 grid grid-cols-2 gap-5 sm:grid-cols-3">{([
            ['Registered sources',run.totalSources],['Sources reached',run.successful],['Read errors',run.errors],['Deferred sources',run.deferred],['Races updated',run.updatedRaces],['{year} editions added',run.confirmed2027Added],
          ] as const).map(([label,value])=><div key={label}><dt className="text-sm text-slate-500">{t(label,{year:run.targetYear??FIRST_SEASON})}</dt><dd className="mt-1 text-2xl font-semibold tabular-nums">{count(value)}</dd></div>)}</dl>
          <p className="mt-5 text-sm text-slate-600">{t('Deferred sources were not rechecked; previous data was retained. Sources without any information about the season are rechecked weekly, and sites that refuse access for several days are retried weekly. A completed report does not mean every source was readable.')}</p>
          <details open={i===0} className="mt-5 border-t pt-4"><summary className="cursor-pointer font-semibold">{t('Report details')}</summary><dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">{([
            ['Sources checked this run',run.attempted],['Waiting for weekly recheck',run.notDueToday],['Sources on parked hosts',run.parkedHostSources],
            ['Irrelevant sources removed',run.droppedSources],['{year} editions from national calendars',run.nationalCalendarNewEditions],['Junior races in national calendars not yet listed',run.nationalCalendarUnmatchedJunior],
            ['Supported data sources',run.supportedSources],['Sources changed',run.changedSources],['Review entries',run.needsReview],['Date conflicts held for review',run.dateConflicts],['Verified UCI {year} competitions',run.calendarVerified2027],['Historical pages without {year} evidence',run.historicalSources],['Unchanged responses',run.notModified],['Retries',run.retries],['Linked legacy IDs',run.legacyIdsMapped],['Unresolved legacy IDs',run.legacyIdsUnmapped],
          ] as const).map(([label,value])=><div key={label}><dt className="text-slate-500">{t(label,{year:run.targetYear??FIRST_SEASON})}</dt><dd className="font-semibold">{count(value)}</dd></div>)}</dl>
          <p className="mt-4 text-sm">{t('Duration')}: {typeof run.durationSeconds==='number'?t('{n} minutes',{n:Math.ceil(run.durationSeconds/60)}):t('Not recorded')}{run.readerVersion?' · '+t('Scanner version {n}',{n:run.readerVersion}):''}</p>
          {run.reviewCategories&&<div className="mt-5"><h3 className="font-semibold">{t('Review breakdown')}</h3><ul className="mt-2 space-y-1 text-sm">{Object.entries(run.reviewCategories).sort((a,b)=>b[1]-a[1]).map(([label,n])=><li key={label}>{reviewLabel(label)}: {count(n)}</li>)}</ul></div>}
          {!!run.topErrorHosts?.length&&<div className="mt-5"><h3 className="font-semibold">{t('Sources with read errors')}</h3><ul className="mt-2 space-y-1 break-words text-sm">{run.topErrorHosts.map(h=><li key={h.host}>{h.host}: {count(h.count)}</li>)}</ul></div>}
          </details>
          {run.reportUrl&&<a href={run.reportUrl} target="_blank" rel="noopener noreferrer" className="mt-5 inline-block text-sm font-semibold text-sky-700 underline">{t('Open full report (JSON)')}</a>}
        </article>)}
      </>}
      <nav className="flex flex-wrap gap-5 border-t pt-5 text-sm"><a href={withLang('/',lang)} className="underline">{t('Race calendar')}</a><a href={withLang('/about',lang)} className="underline">{t('About & methodology')}</a></nav>
    </div>
  </main>;
}
