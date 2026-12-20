import type { U19Race } from './u19-data';
import { englishConfirmation } from './u19-english';

/** How certain the U19 eligibility of a race is (the record's verification bucket). */
export type EligibilityStatus = 'confirmed' | 'conditional' | 'review' | 'no';
/** Where the shown date comes from. */
export type DateStatus = 'uci' | 'official' | 'listed' | 'unconfirmed';

export const ELIGIBILITY_LABEL: Record<EligibilityStatus, string> = {
  confirmed: 'U19 confirmed',
  conditional: 'Conditional U19',
  review: 'Needs review',
  no: 'U19 not confirmed',
};
export const ELIGIBILITY_HELP: Record<EligibilityStatus, string> = {
  confirmed: 'The source explicitly lists a U19 / junior category.',
  conditional: 'U19 riders may take part under conditions set by the organiser.',
  review: 'The source does not yet clearly establish U19 eligibility.',
  no: 'U19 eligibility is not confirmed by the source.',
};
export const DATE_LABEL: Record<DateStatus, string> = {
  uci: 'Date: UCI calendar',
  official: 'Date: official source',
  listed: 'Date: source listing',
  unconfirmed: 'Date provisional',
};
export const DATE_HELP: Record<DateStatus, string> = {
  uci: 'The date is published in the official UCI junior calendar.',
  official: 'The date was confirmed on the official race or federation source by the daily check.',
  listed: 'The date is as listed in the archived source calendar.',
  unconfirmed: 'The exact date is not confirmed. Check with the organiser before planning.',
};

/** An open race: U19 riders start together with riders of other categories. */
export const OPEN_LABEL = 'Open race · all categories';
export const OPEN_HELP = 'U19 riders start together with riders of other categories: every licensed rider can enter, not only juniors.';

export function isOpenRace(race: Pick<U19Race, 'openRace'>): boolean {
  return race.openRace === 1;
}

/** A youth race: U19 riders start together with U17 (cadet) riders only. */
export const YOUTH_LABEL = 'Youth race · with U17 riders';
export const YOUTH_HELP = 'U19 riders start together with U17 (cadet) riders; adult categories do not take part.';

export function isYouthRace(race: Pick<U19Race, 'openRace'>): boolean {
  return race.openRace === 2;
}

const DATE_NOT_CONFIRMED = new Set([
  'Date and U19 eligibility not confirmed', 'Date not confirmed', 'Race date not confirmed', 'U19 confirmed; date under review',
]);

export function eligibilityStatus(race: Pick<U19Race, 'bucket'>): EligibilityStatus {
  return race.bucket === 'confirmed' || race.bucket === 'conditional' || race.bucket === 'review' ? race.bucket : 'no';
}

export function dateStatus(race: Pick<U19Race, 'id' | 'date' | 'confirmation' | 'sourceUpdatedAt'>): DateStatus {
  if (!race.date || DATE_NOT_CONFIRMED.has(englishConfirmation(race.confirmation))) return 'unconfirmed';
  if (race.sourceUpdatedAt || race.id.startsWith('confirmed-2027-')) return 'official';
  if (race.id.startsWith('uci-2027-')) return 'uci';
  return 'listed';
}
