/** Seasons of the calendar, so that a new one starts without a change to the site.
 * The daily reader follows the same rule (scripts/source-sync/season.py).
 */

/** The frozen archive in /data/2026. */
export const ARCHIVE_SEASON = 2026;
/** The first season the daily reader published; its UCI calendar is bundled with the site. */
export const FIRST_SEASON = 2027;

/** The season the daily reader works on: the next one from 1 November. */
export const readerSeason = (now = new Date()): number =>
  Math.max(FIRST_SEASON, now.getUTCFullYear() + (now.getUTCMonth() >= 10 ? 1 : 0));

/** The season the calendar opens with: the next one from 1 December, once a month of races is collected. */
export const openingSeason = (now = new Date()): number =>
  Math.max(FIRST_SEASON, now.getUTCFullYear() + (now.getUTCMonth() === 11 ? 1 : 0));

/** Every season that can be shown, the newest first. */
export const seasons = (now = new Date()): number[] =>
  Array.from({ length: readerSeason(now) - ARCHIVE_SEASON + 1 }, (_, i) => readerSeason(now) - i);

export const seasonEnded = (season: number, now = new Date()): boolean => season < readerSeason(now);

const SEASON_ID = /^(?:uci|confirmed)-(20\d\d)-/;
/** Season of a race ID; IDs of the archive carry no year. */
export const seasonOfId = (id: string): number => Number(SEASON_ID.exec(id)?.[1] ?? ARCHIVE_SEASON);

/** Season of a race; archive races without an exact date belong to the archive. */
export const seasonOf = (race: { date: string }): number =>
  Math.max(ARCHIVE_SEASON, Number(/^(20\d\d)-/.exec(race.date)?.[1] ?? 0));

/** The published feed keeps one table per season: confirmed2027, confirmed2028, …
 * Returns the races of one season, or of all of them; null when the feed has none.
 */
export function confirmedEditions(feed: unknown, season?: number): Record<string, unknown> | null {
  if (!feed || typeof feed !== 'object') return null;
  const tables = Object.entries(feed).filter(([key, value]) => value && typeof value === 'object'
    && (season === undefined ? /^confirmed20\d\d$/.test(key) : key === `confirmed${season}`));
  return tables.length ? Object.assign({}, ...tables.map(([, table]) => table)) as Record<string, unknown> : null;
}

/** IDs of the earlier editions of a race, the previous one first, as far as the feed knows them. */
export function earlierEditions(editions: Record<string, unknown>, id: string): string[] {
  const found: string[] = [];
  const previous = (of: string) => (editions[of] as { source2026Id?: unknown } | undefined)?.source2026Id;
  for (let next = previous(id); typeof next === 'string' && next && next !== id && !found.includes(next); next = previous(next)) found.push(next);
  return found;
}

/** Fill the `{season}` placeholder of a page text. */
export const forSeason = (text: string, season: number): string => text.replace(/\{season\}/g, String(season));
