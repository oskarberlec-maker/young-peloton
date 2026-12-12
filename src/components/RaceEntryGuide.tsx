import type { U19Race } from '@/lib/u19-data';
import { safeUrl } from '@/lib/u19-data';
import { entryLabel, getRaceEntry } from '@/lib/race-entry';
import { useT } from '@/lib/translate';
import { CountryEntryGuide } from './CountryEntryGuide';

export function RaceEntryGuide({ race }: { race: U19Race }) {
  const t = useT();
  const info = getRaceEntry(race);
  return <section aria-label={t('Race entry requirements')} className="rounded-xl border border-sky-200 p-5">
    <h2 className="text-xl font-bold">{t('How to enter this race')}</h2>
    <p className="mt-2 font-semibold">{entryLabel(race, t)}</p>
    {info ? <>
      <p className="mt-2 text-sm">{t(info.details)}</p>
      <p className="mt-2 text-xs text-muted-foreground">{t('Applies to this edition only · Source reviewed {date}. This does not indicate whether registration is still open.', { date: info.checkedAt })}</p>
      <a href={info.sourceUrl} target="_blank" rel="noopener noreferrer" className="mt-2 inline-block text-sm text-sky-700 underline">{t('Entry rules')}</a>
      {info.registrationUrl && <a href={info.registrationUrl} target="_blank" rel="noopener noreferrer" className="ml-4 text-sm text-sky-700 underline">{t('Registration')}</a>}
    </> : <>
      <p className="mt-2 text-sm">{t('Individual, club / team or invitation-only entry has not yet been verified for this edition. Ask the organiser before planning participation.')}</p>
      {safeUrl(race.sourceUrl) && <a href={race.sourceUrl} target="_blank" rel="noopener noreferrer" className="mt-2 inline-block text-sm text-sky-700 underline">{t('Check the event source for entry details')}</a>}
    </>}
    <details className="mt-4">
      <summary className="cursor-pointer text-sm font-semibold">{t('General country rules — separate from this race’s entry conditions')}</summary>
      <CountryEntryGuide codes={[race.countryCode]} />
    </details>
  </section>;
}
