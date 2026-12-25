import { CalendarCheck, CalendarClock, CircleCheck, CircleHelp, CircleSlash, Ban, Users } from 'lucide-react';
import type { U19Race } from '@/lib/u19-data';
import { DATE_HELP, DATE_LABEL, ELIGIBILITY_HELP, ELIGIBILITY_LABEL, OPEN_HELP, OPEN_LABEL, YOUTH_HELP, YOUTH_LABEL, dateStatus, eligibilityStatus, isOpenRace, isYouthRace } from '@/lib/race-status';
import { useT } from '@/lib/translate';


/**
 * Visible confirmation labels: U19 eligibility, where the date comes from, and cancellations.
 * What is confirmed stays quiet; doubts (dashed frame) and cancellations (red) stand out.
 */
export function RaceStatusBadges({ race, className = '' }: {
  race: Pick<U19Race, 'id' | 'date' | 'bucket' | 'confirmation' | 'state' | 'sourceUpdatedAt' | 'openRace'>;
  className?: string;
}) {
  const t = useT();
  const eligibility = eligibilityStatus(race);
  const date = dateStatus(race);
  const EligibilityIcon = eligibility === 'confirmed' ? CircleCheck : eligibility === 'no' ? CircleSlash : CircleHelp;
  const DateIcon = date === 'unconfirmed' || date === 'listed' ? CalendarClock : CalendarCheck;
  return <ul className={`yp-tags ${className}`} aria-label={t('Confirmation status')}>
    {race.state === 'cancelled' && <li data-tone="off"><Ban size={14} aria-hidden="true" />{t('Cancelled')}</li>}
    <li data-tone={eligibility === 'confirmed' ? undefined : 'doubt'} title={t(ELIGIBILITY_HELP[eligibility])}>
      <EligibilityIcon size={14} aria-hidden="true" />{t(ELIGIBILITY_LABEL[eligibility])}
    </li>
    {isOpenRace(race) && <li data-tone="open" title={t(OPEN_HELP)}>
      <Users size={14} aria-hidden="true" />{t(OPEN_LABEL)}
    </li>}
    {isYouthRace(race) && <li data-tone="open" title={t(YOUTH_HELP)}>
      <Users size={14} aria-hidden="true" />{t(YOUTH_LABEL)}
    </li>}
    <li data-tone={date === 'unconfirmed' ? 'doubt' : undefined} title={t(DATE_HELP[date])}>
      <DateIcon size={14} aria-hidden="true" />{t(DATE_LABEL[date])}
    </li>
  </ul>;
}

/** Short explanation of the labels, shown once above lists. */
export function RaceStatusLegend() {
  const t = useT();
  return <details className="text-[.9375rem] text-ink-soft">
    <summary className="inline-flex min-h-11 items-center yp-link text-ink">{t('What do the labels mean?')}</summary>
    <dl className="yp-note mt-1 grid gap-x-8 gap-y-2 sm:grid-cols-2">
      {(Object.keys(ELIGIBILITY_LABEL) as (keyof typeof ELIGIBILITY_LABEL)[]).map(key =>
        <div key={key}><dt className="inline font-semibold text-ink">{t(ELIGIBILITY_LABEL[key])}:</dt> <dd className="inline">{t(ELIGIBILITY_HELP[key])}</dd></div>)}
      <div><dt className="inline font-semibold text-ink">{t(OPEN_LABEL)}:</dt> <dd className="inline">{t(OPEN_HELP)}</dd></div>
      <div><dt className="inline font-semibold text-ink">{t(YOUTH_LABEL)}:</dt> <dd className="inline">{t(YOUTH_HELP)}</dd></div>
      {(Object.keys(DATE_LABEL) as (keyof typeof DATE_LABEL)[]).map(key =>
        <div key={key}><dt className="inline font-semibold text-ink">{t(DATE_LABEL[key])}:</dt> <dd className="inline">{t(DATE_HELP[key])}</dd></div>)}
    </dl>
  </details>;
}
