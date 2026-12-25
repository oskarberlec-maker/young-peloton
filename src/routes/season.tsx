import { SiteFooter } from '@/components/SiteFooter';
import { SiteHeader } from '@/components/SiteHeader';
import { createFileRoute, Link } from '@tanstack/react-router';
import { useEffect, useMemo, useState, type ChangeEvent } from 'react';
import { CalendarDays, Download, Upload } from 'lucide-react';
import { loadU19Races, niceDate, type U19Race } from '@/lib/u19-data';
import { downloadIcs } from '@/lib/race-calendar';
import { useRacingSeason } from '@/lib/use-racing-season';
import { earlierEditions, readerSeason, seasonOf, seasonOfId, seasons } from '@/lib/season';
import { safeSavedIds } from '@/lib/season-storage';
import { SeasonRidge } from '@/components/SeasonProfile';
import { RaceItinerary } from '@/components/RaceItinerary';
import { SavedRaceAlertsPanel } from '@/components/SavedRaceAlertsPanel';
import { PushNotificationPanel } from '@/components/PushNotificationPanel';
import { langFromSearch, langSearch, useLang, validateLangSearch, withLang } from '@/lib/i18n';
import { tr, useT } from '@/lib/translate';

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
    <SiteHeader active="saved">
      <div className="yp-wrap yp-page-title">
        <h1 className="yp-title">{t('Saved races on this device')}</h1>
        <p className="yp-hero-text">{t('Tap Save on any race to keep it here. Your list is stored in this browser, not in an online account. It is not synced to other devices.')}</p>
      </div>
      <SeasonRidge />
    </SiteHeader>
    <div className="yp-wrap space-y-14 pb-6 pt-10">
      <section aria-label={t('Saved races')}>
        <div className="flex flex-wrap items-end justify-between gap-4">
          <h2 className="yp-heading">{t('Saved races ({n})', { n: saved.length })}</h2>
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={exportBackup} disabled={!ready || saved.length === 0} className="yp-button"><Download size={17} aria-hidden="true" /> {t('Backup (.json)')}</button>
            <label className="yp-button cursor-pointer focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-ink"><Upload size={17} aria-hidden="true" /> {t('Restore backup')}
              <input className="sr-only" type="file" accept=".json,application/json" onChange={e => void importBackup(e)} aria-label={t('Restore saved races backup')} />
            </label>
            <button type="button" disabled={selected.length === 0} onClick={() => downloadIcs(selected, lang)} className="yp-button"><CalendarDays size={17} aria-hidden="true" /> {t('Calendar (.ics)')}</button>
          </div>
        </div>
        <div className="mt-4 space-y-3">
          {error && <p role="alert" className="font-semibold text-flamme">{t(error)}</p>}
          {importMessage && <p role="status">{importMessage}</p>}
          {(!ready || loading) && <p role="status" className="text-ink-soft">{t('Loading saved races…')}</p>}
          {loadError && <p role="alert" className="font-semibold text-flamme">{t('Could not load race details:')} {loadError}</p>}
        </div>
        {ready && !loading && saved.length === 0 && <div className="yp-note mt-4 py-10 text-center">
          <p className="text-lg">{t('You have no saved races yet.')}</p>
          <a href={withLang('/', lang)} className="yp-button yp-button-solid mt-4">{t('Explore races')}</a>
        </div>}
        <RaceItinerary races={selected} saved={saved} onToggle={r => void toggle(r.id)} extra={r => {
          const next = nextEditions.get(r.id);
          return next && <p className="!text-ink"><strong>{t('{year} date confirmed', { year: seasonOf(next) })}:</strong> {date(next.date)}{next.enddate !== next.date ? ' – ' + date(next.enddate) : ''}{' '}
            <Link to="/race/$raceId" params={{ raceId: next.id }} search={langSearch(lang)} className="yp-link whitespace-nowrap">{t('View {year} edition', { year: seasonOf(next) })}</Link></p>;
        }} />
        {missing.length > 0 && !loading && !loadError && <p className="mt-6">{t('{n} saved race(s) are not in the currently published calendar. Their saved IDs are preserved in your backup.', { n: missing.length })}</p>}
        <p className="mt-8 max-w-[72ch] text-[.9375rem] text-ink-soft">
          {t("Clearing your browser's website data or using another browser or device can remove this list. Export a backup to keep a copy.")}
        </p>
        {saved.length > 0 && <button type="button" onClick={() => { if (window.confirm(t('Remove all saved races from this device?'))) void clearAll(); }}
          className="mt-3 min-h-11 font-semibold text-flamme underline decoration-2 underline-offset-4">{t('Remove all saved races')}</button>}
      </section>
      <PushNotificationPanel savedCount={saved.length} />
      <SavedRaceAlertsPanel savedCount={saved.length} />
    </div>
    <SiteFooter />
  </main>;
}
