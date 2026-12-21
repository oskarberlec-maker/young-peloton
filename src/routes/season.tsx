import { SiteHeader } from '@/components/SiteHeader';
import { createFileRoute, Link } from '@tanstack/react-router';
import { useEffect, useMemo, useState, type ChangeEvent } from 'react';
import { Bookmark, CalendarDays, Download, Upload } from 'lucide-react';
import { countryLabel, loadU19Races, niceDate, type U19Race } from '@/lib/u19-data';
import { downloadIcs } from '@/lib/race-calendar';
import { useRacingSeason } from '@/lib/use-racing-season';
import { earlierEditions, readerSeason, seasonOf, seasonOfId, seasons } from '@/lib/season';
import { safeSavedIds } from '@/lib/season-storage';
import { getRaceLevel } from '@/lib/race-level';
import { SavedRaceAlertsPanel } from '@/components/SavedRaceAlertsPanel';
import { PushNotificationPanel } from '@/components/PushNotificationPanel';
import { RaceStatusBadges } from '@/components/RaceStatusBadges';
import { langFromSearch, langSearch, useLang, validateLangSearch, withLang } from '@/lib/i18n';
import { raceLevelText, racePlace, tr, useT } from '@/lib/translate';
import { displayRaceName } from '@/lib/race-name';

export const Route = createFileRoute('/season')({
  validateSearch: validateLangSearch,
  head: ({ match }) => {
    const lang = langFromSearch(match.search);
    return { meta: [
      { title: tr('Saved races on this device — Young Peloton', lang) },
      { name: 'description', content: tr('Your locally saved European U19 cycling races, available without an account.', lang) },
      { name: 'robots', content: 'noindex,follow' },
    ], links: [{ rel:'canonical',href:'https://www.youngpeloton.eu/season' }] };
  },
  component: SavedPage,
});

function SavedPage() {
  const { saved, ready, error, toggle, clearAll, importIds } = useRacingSeason();
  const t = useT();
  const { lang, locale } = useLang();
  const date = (d: string) => niceDate(d, locale, t('Date unconfirmed'));
  const [races, setRaces] = useState<U19Race[]>([]);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [importMessage, setImportMessage] = useState('');
  const oldest = useMemo(() => saved.length ? Math.min(readerSeason(), ...saved.map(seasonOfId)) : 0, [saved]);

  useEffect(() => {
    if (!ready) return;
    if (!oldest) { setRaces([]); setLoading(false); setLoadError(''); return; }
    const controller = new AbortController();
    setLoading(true);
    setLoadError('');
    // Include later editions even if the user only bookmarked the race of an earlier season.
    void Promise.all(seasons().filter(y => y >= oldest).map(y => loadU19Races(undefined, controller.signal, y)))
      .then(results => { if (!controller.signal.aborted) setRaces(results.flatMap(x => x.races)); })
      .catch(reason => { if (!controller.signal.aborted) setLoadError(String(reason)); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [ready, oldest]);

  const savedSet = useMemo(() => new Set(saved), [saved]);
  const selected = useMemo(() => races.filter(r => savedSet.has(r.id))
    .sort((a,b) => a.date.localeCompare(b.date)), [races, savedSet]);
  const missing = !loading && !loadError ? saved.filter(id => !races.some(r => r.id === id)) : [];
  // The newest known edition of every earlier race; of two on one race, the first in the calendar.
  const nextEditions = useMemo(() => {
    const byId = Object.fromEntries(races.map(r => [r.id, r]));
    const result = new Map<string, U19Race>();
    for (const r of races) for (const id of earlierEditions(byId, r.id)) {
      const known = result.get(id);
      if (!known || seasonOf(r) > seasonOf(known) || (seasonOf(r) === seasonOf(known) && r.date < known.date)) result.set(id, r);
    }
    return result;
  }, [races]);

  const exportBackup = () => {
    const data = JSON.stringify({ format: 'young-peloton-bookmarks-v1', savedRaceIds: saved }, null, 2);
    const url = URL.createObjectURL(new Blob([data], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url; a.download = 'young-peloton-saved-races.json';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
  };

  const importBackup = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    try {
      if (file.size > 1024 * 1024) throw new Error(t('File is too large.'));
      const data: unknown = JSON.parse(await file.text());
      if (!data || typeof data !== 'object' ||
        (data as { format?: unknown }).format !== 'young-peloton-bookmarks-v1' ||
        !Array.isArray((data as { savedRaceIds?: unknown }).savedRaceIds))
        throw new Error(t('Not a Young Peloton saved-races backup.'));
      const ids = safeSavedIds((data as { savedRaceIds: unknown }).savedRaceIds);
      setImportMessage(importIds(ids) ? t('Imported {n} race IDs into this device.', { n: ids.length }) : t('Could not save the imported races.'));
    } catch (reason) {
      setImportMessage(reason instanceof SyntaxError ? t('Could not read backup.') : reason instanceof Error ? reason.message : t('Could not read backup.'));
    }
  };

  return <main className="min-h-screen bg-background text-foreground">
    <SiteHeader />
    <div className="mx-auto max-w-6xl space-y-7 px-5 py-10">
      <div>
        <p className="text-xs font-bold uppercase tracking-widest text-sky-700">{t('No login required')}</p>
        <h1 className="mt-2 text-3xl font-extrabold md:text-5xl">{t('Saved races on this device')}</h1>
        <p className="mt-3 max-w-2xl text-muted-foreground">{t('Tap Save on any race to keep it here. Your list is stored in this browser, not in an online account. It is not synced to other devices.')}</p>
      </div>
      <p className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
        {t("Clearing your browser's website data or using another browser or device can remove this list. Export a backup to keep a copy.")}
      </p>
      <PushNotificationPanel savedCount={saved.length} />
      <SavedRaceAlertsPanel savedCount={saved.length} />
      <section className="space-y-4" aria-label={t('Saved races')}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="flex items-center gap-2 text-2xl font-bold"><Bookmark size={20}/> {t('Saved races ({n})', { n: saved.length })}</h2>
          <div className="flex flex-wrap items-center gap-2">
            <button onClick={exportBackup} disabled={!ready || saved.length === 0} className="inline-flex items-center gap-2 rounded-md border px-3 py-2 text-sm disabled:opacity-50"><Download size={15}/> {t('Backup (.json)')}</button>
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm"><Upload size={15}/> {t('Restore backup')}
              <input className="sr-only" type="file" accept=".json,application/json" onChange={e => void importBackup(e)} aria-label={t('Restore saved races backup')} />
            </label>
            <button disabled={selected.length === 0} onClick={() => downloadIcs(selected, lang)} className="inline-flex items-center gap-2 rounded-md border px-3 py-2 text-sm disabled:opacity-50"><CalendarDays size={15}/> {t('Calendar (.ics)')}</button>
          </div>
        </div>
        {error && <p role="alert" className="text-red-700">{t(error)}</p>}
        {importMessage && <p role="status" className="text-sm">{importMessage}</p>}
        {(!ready || loading) && <p role="status" className="text-sm text-muted-foreground">{t('Loading saved races…')}</p>}
        {loadError && <p role="alert" className="text-red-700">{t('Could not load race details:')} {loadError}</p>}
        {ready && !loading && saved.length === 0 && <div className="rounded-xl border p-8 text-center">
          <p>{t('You have no saved races yet.')}</p>
          <a href={withLang('/', lang)} className="mt-3 inline-block rounded-md bg-slate-950 px-5 py-2 font-semibold text-white">{t('Explore races')}</a>
        </div>}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {selected.map(r => {
            const next = nextEditions.get(r.id);
            return <article key={r.id} className="rounded-xl border p-4">
            <p className="text-sm font-semibold text-sky-700">{date(r.date)}{r.enddate && r.enddate !== r.date ? ' – ' + date(r.enddate) : ''}</p>
            <h3 className="mt-2 font-bold"><Link to="/race/$raceId" params={{raceId:r.id}} search={langSearch(lang)} className="hover:underline">{displayRaceName(r.name)}</Link></h3>
            <p className="mt-1 text-sm text-muted-foreground">{racePlace(r.place, lang)} · {countryLabel(r.countryCode, r.country, lang)}</p>
            <RaceStatusBadges race={r} className="mt-2" />
            <p className="mt-2 text-xs text-muted-foreground">{raceLevelText(getRaceLevel(r), lang).label}</p>
            {next && <div className="mt-3 rounded-lg border border-sky-200 bg-sky-50 p-3 text-sm">
              <p className="font-bold text-sky-900">{t('{year} date confirmed', { year: seasonOf(next) })}</p>
              <p className="mt-1 text-slate-800">{date(next.date)}{next.enddate !== next.date ? ' – ' + date(next.enddate) : ''}</p>
              <Link to="/race/$raceId" params={{raceId:next.id}} search={langSearch(lang)}
                className="mt-1 inline-block font-semibold text-sky-800 underline">{t('View {year} edition', { year: seasonOf(next) })}</Link>
            </div>}
            <button className="mt-3 rounded-md border px-3 py-1 text-sm" onClick={() => void toggle(r.id)}>{t('Remove from device')}</button>
          </article>;
          })}
        </div>
        {missing.length > 0 && !loading && !loadError && <p className="text-sm text-amber-800">{t('{n} saved race(s) are not in the currently published calendar. Their saved IDs are preserved in your backup.', { n: missing.length })}</p>}
        {saved.length > 0 && <button onClick={() => { if (window.confirm(t('Remove all saved races from this device?'))) void clearAll(); }}
          className="rounded-md border border-red-300 px-3 py-2 text-sm text-red-700">{t('Remove all saved races')}</button>}
      </section>
    </div>
  </main>;
}
