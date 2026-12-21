import { useCallback } from 'react';
import { useLang, type Lang } from './i18n';
import { englishCategory, englishConfirmation, englishPlace, englishRaceNote, englishRaceType } from './u19-english';
import { displayPlace } from './race-name';
import type { RaceLevelInfo } from './race-level';
import { FIRST_SEASON } from './season';
import { UI_DICT } from './dict/ui';
import { DATA_DICT } from './dict/race-data';
import { NOTES_DICT } from './dict/race-notes';
import { COUNTRY_DICT } from './dict/country';
import { INSTALL_DICT } from './dict/install';

/**
 * Translations keyed by the English text: [Slovenian, Italian, German, French].
 * English remains the source language of the code and of all derived labels, so
 * tests and data helpers keep working with English; text is translated when shown.
 * Official race and venue names are proper names and are never translated.
 */
export type Row = readonly [sl: string, it: string, de: string, fr: string];
export type Dict = Readonly<Record<string, Row>>;

const COLUMN = { sl: 0, it: 1, de: 2, fr: 3 } as const;
const DICT: Dict = { ...DATA_DICT, ...NOTES_DICT, ...COUNTRY_DICT, ...INSTALL_DICT, ...UI_DICT };

export type Vars = Readonly<Record<string, string | number>>;

/** Translate an English text; `{name}` placeholders are filled from vars. */
export function tr(en: string, lang: Lang, vars?: Vars): string {
  let out = en;
  if (lang !== 'en') {
    const row = DICT[en];
    if (row) out = row[COLUMN[lang]];
  }
  if (vars) out = out.replace(/\{(\w+)\}/g, (match: string, key: string) => {
    const value = vars[key];
    return value === undefined ? match : String(value);
  });
  return out;
}

/** Whether a translation exists (used by tests to catch missing keys). */
export const hasTranslation = (en: string) => Object.prototype.hasOwnProperty.call(DICT, en);

/** `t('English text', {n: 3})` in the active interface language. */
export function useT() {
  const { lang } = useLang();
  return useCallback((en: string, vars?: Vars) => tr(en, lang, vars), [lang]);
}

/* ------------------------------------------------------------------ */
/* Race data labels                                                    */
/* ------------------------------------------------------------------ */

export const raceCategory = (sex: string, lang: Lang) => tr(englishCategory(sex), lang);
export const raceType = (type: string, lang: Lang) => tr(englishRaceType(type), lang);
export const raceConfirmation = (value: string, lang: Lang) => tr(englishConfirmation(value), lang);

const JUNIOR_ROWS = /^Published actual classifications; explicitly listed individual juniors aged 17–18: (\d+)$/;
const UCI_ROWS = /^(\d+) UCI placings published; completeness of the results sheet not established$/;
const DISCIPLINE_REVIEW = 'Discipline needs review: the event title says cyclo-cross but the FFC listing categorises it as road.';

/** Source note of a race, translated where the wording is known. */
export function raceNote(value: string, lang: Lang): string {
  const en = englishRaceNote(value);
  if (!en || lang === 'en') return en;
  if (en.startsWith(DISCIPLINE_REVIEW + ' ')) return tr(DISCIPLINE_REVIEW, lang) + ' ' + raceNote(en.slice(DISCIPLINE_REVIEW.length + 1), lang);
  const junior = JUNIOR_ROWS.exec(en);
  if (junior) return tr('Published actual classifications; explicitly listed individual juniors aged 17–18: {n}', lang, { n: junior[1]! });
  const uci = UCI_ROWS.exec(en);
  if (uci) return tr('{n} UCI placings published; completeness of the results sheet not established', lang, { n: uci[1]! });
  if (hasTranslation(en)) return tr(en, lang);
  // The daily reader writes the same sentences every season; the dictionary holds them for the first one.
  const years = [...new Set(en.match(/\b20\d\d\b/g) ?? [])];
  const first = String(FIRST_SEASON);
  if (years.length === 1 && hasTranslation(en.replaceAll(years[0]!, first))) return tr(en.replaceAll(years[0]!, first), lang).replaceAll(first, years[0]!);
  return en;
}

/** Venue in a uniform spelling, or a translated "not specified". */
export function racePlace(place: string | null | undefined, lang: Lang): string {
  const en = englishPlace(place);
  return en === 'Venue not specified' ? tr(en, lang) : displayPlace(en);
}

/** Race level with every descriptive field translated (UCI class codes stay as published). */
export function raceLevelText(level: RaceLevelInfo, lang: Lang): RaceLevelInfo {
  return {
    level: level.level,
    label: tr(level.label, lang),
    subtype: tr(level.subtype, lang),
    method: tr(level.method, lang),
    basis: tr(level.basis, lang),
  };
}

/** "Start date: 2027-04-01 → 2027-04-02" change notes stored on the device. */
export function savedChangeText(change: string, lang: Lang): string {
  if (lang === 'en') return change;
  const confirmed = /^(20\d\d) race date confirmed: (.+)$/.exec(change);
  if (confirmed) return tr('{year} race date confirmed: {date}', lang, { year: confirmed[1]!, date: confirmed[2]! });
  const field = /^([^:]+): (.*) → (.*)$/.exec(change);
  if (!field) return change;
  const side = (value: string) => (value === 'not listed' ? tr('not listed', lang) : value);
  return `${tr(field[1]!, lang)}: ${side(field[2]!)} → ${side(field[3]!)}`;
}
