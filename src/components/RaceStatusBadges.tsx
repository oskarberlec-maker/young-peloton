import { CalendarCheck, CalendarClock, CircleCheck, CircleHelp, CircleSlash, Ban, Users } from 'lucide-react';
import type { U19Race } from '@/lib/u19-data';
import { DATE_HELP, DATE_LABEL, ELIGIBILITY_HELP, ELIGIBILITY_LABEL, OPEN_HELP, OPEN_LABEL, YOUTH_HELP, YOUTH_LABEL, dateStatus, eligibilityStatus, isOpenRace, isYouthRace } from '@/lib/race-status';
import { useT } from '@/lib/translate';

const ELIGIBILITY_STYLE = {
  confirmed: 'border-emerald-200 bg-emerald-50 text-emerald-900',
  conditional: 'border-amber-200 bg-amber-50 text-amber-900',
  review: 'border-orange-200 bg-orange-50 text-orange-900',
  no: 'border-slate-200 bg-slate-100 text-slate-700',
} as const;
const DATE_STYLE = {
  uci: 'border-sky-200 bg-sky-50 text-sky-900',
  official: 'border-sky-200 bg-sky-50 text-sky-900',
  listed: 'border-slate-200 bg-white text-slate-700',
  unconfirmed: 'border-amber-300 bg-amber-50 text-amber-900',
} as const;

/** Visible confirmation labels: U19 eligibility, where the date comes from, and cancellations. */
export function RaceStatusBadges({ race, className = '' }: {
  race: Pick<U19Race, 'id' | 'date' | 'bucket' | 'confirmation' | 'state' | 'sourceUpdatedAt' | 'openRace'>;
  className?: string;
}) {
  const t = useT();
  const eligibility = eligibilityStatus(race);
  const date = dateStatus(race);
  const EligibilityIcon = eligibility === 'confirmed' ? CircleCheck : eligibility === 'no' ? CircleSlash : CircleHelp;
  const DateIcon = date === 'unconfirmed' || date === 'listed' ? CalendarClock : CalendarCheck;
  const badge = 'inline-flex items-center gap-1 rounded border px-2 py-0.5 font-semibold';
  return <ul className={`flex flex-wrap gap-1.5 text-xs ${className}`} aria-label={t('Confirmation status')}>
    {race.state === 'cancelled' && <li className={`${badge} border-red-200 bg-red-50 text-red-800`}><Ban size={13} aria-hidden="true" />{t('Cancelled')}</li>}
    <li className={`${badge} ${ELIGIBILITY_STYLE[eligibility]}`} title={t(ELIGIBILITY_HELP[eligibility])}>
      <EligibilityIcon size={13} aria-hidden="true" />{t(ELIGIBILITY_LABEL[eligibility])}
    </li>
    {isOpenRace(race) && <li className={`${badge} border-violet-200 bg-violet-50 text-violet-900`} title={t(OPEN_HELP)}>
      <Users size={13} aria-hidden="true" />{t(OPEN_LABEL)}
    </li>}
    {isYouthRace(race) && <li className={`${badge} border-violet-200 bg-violet-50 text-violet-900`} title={t(YOUTH_HELP)}>
      <Users size={13} aria-hidden="true" />{t(YOUTH_LABEL)}
    </li>}
    <li className={`${badge} ${DATE_STYLE[date]}`} title={t(DATE_HELP[date])}>
      <DateIcon size={13} aria-hidden="true" />{t(DATE_LABEL[date])}
    </li>
  </ul>;
}

/** Short explanation of the labels, shown once above lists. */
export function RaceStatusLegend() {
  const t = useT();
  return <details className="mb-4 text-xs text-slate-600">
    <summary className="cursor-pointer font-semibold text-slate-700">{t('What do the labels mean?')}</summary>
    <dl className="mt-2 grid gap-x-6 gap-y-1.5 sm:grid-cols-2">
      {(Object.keys(ELIGIBILITY_LABEL) as (keyof typeof ELIGIBILITY_LABEL)[]).map(key =>
        <div key={key}><dt className="inline font-semibold">{t(ELIGIBILITY_LABEL[key])}:</dt> <dd className="inline">{t(ELIGIBILITY_HELP[key])}</dd></div>)}
      <div><dt className="inline font-semibold">{t(OPEN_LABEL)}:</dt> <dd className="inline">{t(OPEN_HELP)}</dd></div>
      <div><dt className="inline font-semibold">{t(YOUTH_LABEL)}:</dt> <dd className="inline">{t(YOUTH_HELP)}</dd></div>
      {(Object.keys(DATE_LABEL) as (keyof typeof DATE_LABEL)[]).map(key =>
        <div key={key}><dt className="inline font-semibold">{t(DATE_LABEL[key])}:</dt> <dd className="inline">{t(DATE_HELP[key])}</dd></div>)}
    </dl>
  </details>;
}
