import type { U19Race } from '@/lib/u19-data';
import { safeUrl } from '@/lib/u19-data';
import { entryLabel, getRaceEntry } from '@/lib/race-entry';
import { useT } from '@/lib/translate';
import { CountryEntryGuide } from './CountryEntryGuide';

export function RaceEntryGuide({ race }: { race: U19Race }) {
  const t = useT();
  const info = getRaceEntry(race);
  return <section aria-label={t('Race entry requirements')} className="yp-panel">
    <h2 className="yp-heading">{t('How to enter this race')}</h2>
    <p className="mt-3 text-lg font-semibold">{entryLabel(race, t)}</p>
    {info ? <>
      <p className="mt-1 max-w-[72ch]">{t(info.details)}</p>
      <p className="mt-2 max-w-[72ch] text-[.9375rem] text-ink-soft">{t('Applies to this edition only · Source reviewed {date}. This does not indicate whether registration is still open.', { date: info.checkedAt })}</p>
      <a href={info.sourceUrl} target="_blank" rel="noopener noreferrer" className="mt-1 inline-flex min-h-11 items-center yp-link">{t('Entry rules')}</a>
      {info.registrationUrl && <a href={info.registrationUrl} target="_blank" rel="noopener noreferrer" className="ml-6 inline-flex min-h-11 items-center yp-link">{t('Registration')}</a>}
    </> : <>
      <p className="mt-1 max-w-[72ch]">{t('Individual, club / team or invitation-only entry has not yet been verified for this edition. Ask the organiser before planning participation.')}</p>
      {safeUrl(race.sourceUrl) && <a href={race.sourceUrl} target="_blank" rel="noopener noreferrer" className="mt-1 inline-flex min-h-11 items-center yp-link">{t('Check the event source for entry details')}</a>}
    </>}
    <details className="mt-3">
      <summary className="py-2 font-semibold">{t('General country rules — separate from this race’s entry conditions')}</summary>
      <CountryEntryGuide codes={[race.countryCode]} />
    </details>
  </section>;
}
