import type { U19Race } from './u19-data';
import type { Lang, Translations } from './i18n';

/**
 * The season drawn as a stage profile: the more races in a week, the higher the climb.
 * Positions (0–1) run from 1 January to 31 December, so a month always sits in the same place.
 */

const DAY = 86400000;
const utc = (iso: string) => Date.parse(`${iso}T00:00:00Z`);
const iso = (time: number) => new Date(time).toISOString().slice(0, 10);

export type SeasonWeek = { start: string; end: string; count: number; at: number };
type Dated = Pick<U19Race, 'date' | 'enddate'>;

const daysIn = (year: number) => (Date.UTC(year + 1, 0, 1) - Date.UTC(year, 0, 1)) / DAY;

/** Where a date sits on the season axis, 0–1. */
export function seasonPosition(date: string): number {
  const year = Number(date.slice(0, 4));
  return ((utc(date) - Date.UTC(year, 0, 1)) / DAY + 0.5) / daysIn(year);
}

/** Calendar weeks (Monday to Sunday) of a year, cut off at 1 January and 31 December. */
export function seasonWeeks(races: Dated[], year: number): SeasonWeek[] {
  const first = Date.UTC(year, 0, 1), last = Date.UTC(year, 11, 31);
  const offset = (new Date(first).getUTCDay() + 6) % 7;
  const weeks: SeasonWeek[] = [];
  for (let monday = first - offset * DAY; monday <= last; monday += 7 * DAY) {
    const start = Math.max(first, monday), end = Math.min(last, monday + 6 * DAY);
    weeks.push({ start: iso(start), end: iso(end), count: 0, at: ((start + end) / 2 - first) / DAY / daysIn(year) + 0.5 / daysIn(year) });
  }
  const weekOf = (date: string) => Math.floor(((utc(date) - first) / DAY + offset) / 7);
  for (const race of races) {
    if (!race.date) continue;
    // A stage race counts in every week it touches, exactly like the date filter of the list.
    const from = Math.max(0, weekOf(race.date));
    const to = Math.min(weeks.length - 1, weekOf(race.enddate >= race.date ? race.enddate : race.date));
    for (let i = from; i <= to; i++) weeks[i]!.count++;
  }
  return weeks;
}

/** Races per month; a race over the turn of a month counts in both, like the month filter. */
export function seasonMonths(races: Dated[]): number[] {
  const months = Array.from({ length: 12 }, () => 0);
  for (const race of races) {
    if (!race.date) continue;
    const from = Number(race.date.slice(5, 7)), to = race.enddate > race.date ? Number(race.enddate.slice(5, 7)) : from;
    for (let m = from; m <= to; m++) months[m - 1]!++;
  }
  return months;
}

export const SAMPLES = 313;
/** Surface heights 0–1 at evenly spaced points: weekly counts, smoothed so that a road could follow them. */
export function seasonSurface(weeks: Pick<SeasonWeek, 'count' | 'at'>[], spread = 0.021): number[] {
  const heights = Array.from({ length: SAMPLES }, (_, i) => {
    const x = i / (SAMPLES - 1);
    let sum = 0, weight = 0;
    for (const week of weeks) {
      const w = Math.exp(-(((week.at - x) / spread) ** 2));
      sum += w * week.count; weight += w;
    }
    return weight ? sum / weight : 0;
  });
  const top = Math.max(...heights);
  return top > 0 ? heights.map(h => h / top) : heights;
}

/** Height of the surface at a position 0–1. */
export function heightAt(surface: number[], position: number): number {
  const x = Math.min(1, Math.max(0, position)) * (surface.length - 1);
  const i = Math.min(surface.length - 2, Math.floor(x));
  return surface[i]! + (surface[i + 1]! - surface[i]!) * (x - i);
}

/** Vertical layout shared by the drawing, the riders and the labels, as shares of the box height. */
export const GROUND = 0.2;
export const RISE = 0.6;
export const surfaceY = (height: number) => 1 - GROUND - RISE * height;

export function surfacePath(surface: number[]): string {
  const points = surface.map((h, i) => `${((i / (surface.length - 1)) * 1000).toFixed(1)} ${(surfaceY(h) * 1000).toFixed(1)}`);
  return `M0 1000L${points.join('L')}L1000 1000Z`;
}

/** Thin verticals from the ground to the surface, one for every week, as in a printed profile. */
export function weekLines(surface: number[]): string {
  const ground = ((1 - GROUND) * 1000).toFixed(1);
  return Array.from({ length: 52 }, (_, i) => {
    const at = (i + 1) / 53;
    return `M${(at * 1000).toFixed(1)} ${ground}V${(surfaceY(heightAt(surface, at)) * 1000).toFixed(1)}`;
  }).join('');
}

/** Races every junior knows, by the title in the UCI calendar. Shown on the profile when a season has them. */
const LANDMARKS: [RegExp, string][] = [
  [/road world championships/i, 'World Championships'],
  [/^paris.{1,3}roubaix/i, 'Paris-Roubaix Juniors'],
  [/course de la paix/i, 'Course de la Paix'],
  [/road european championships/i, 'European Championships'],
  [/giro d(ella|i) lunigiana/i, 'Giro della Lunigiana'],
  [/pays de vaud/i, 'Tour du Pays de Vaud'],
  [/kuurne.*brussel/i, 'Kuurne-Brussel-Kuurne'],
  [/trophée centre morbihan/i, 'Trophée Morbihan'],
  [/classique des alpes/i, 'Classique des Alpes'],
  [/ain bugey valromey/i, 'Ain Bugey Valromey'],
  [/vuelta.*ribera del duero/i, 'Ribera del Duero'],
  [/aubel.*stavelot/i, 'Aubel-Thimister-Stavelot'],
  [/saarland trofeo/i, 'Saarland Trofeo'],
  [/rüebliland/i, 'GP Rüebliland'],
  [/e3 saxo/i, 'E3 Saxo Classic'],
];
export type Landmark = { id: string; label: string; at: number };

export function seasonLandmarks(races: Pick<U19Race, 'id' | 'name' | 'date' | 'enddate' | 'sex'>[], gap = 0.024): Landmark[] {
  const found: Landmark[] = [];
  for (const [title, label] of LANDMARKS) {
    const race = races.find(r => r.date && title.test(r.name));
    if (!race) continue;
    const from = seasonPosition(race.date), to = race.enddate > race.date ? seasonPosition(race.enddate) : from;
    const at = (from + to) / 2;
    if (found.every(other => Math.abs(other.at - at) >= gap)) found.push({ id: race.id, label, at });
  }
  return found.sort((a, b) => a.at - b.at);
}

const RACES: Translations<Partial<Record<Intl.LDMLPluralRule, string>> & { other: string }> = {
  en: { one: 'race', other: 'races' },
  sl: { one: 'dirka', two: 'dirki', few: 'dirke', other: 'dirk' },
  it: { one: 'gara', other: 'gare' },
  de: { other: 'Rennen' },
  fr: { one: 'course', other: 'courses' },
};
/** "1 race", "2 dirki", "27 Rennen". */
export function raceCount(n: number, lang: Lang, locale: string): string {
  const forms = RACES[lang];
  return `${n.toLocaleString(locale)} ${forms[new Intl.PluralRules(locale).select(n)] ?? forms.other}`;
}
