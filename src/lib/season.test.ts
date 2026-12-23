import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { confirmedEditions, earlierEditions, forSeason, openingSeason, readerSeason, seasonEnded, seasonOf, seasonOfId, seasons } from './season';

const day = (iso: string) => new Date(iso + 'T12:00:00Z');

describe('season change', () => {
  it('lets the reader start on 1 November and the calendar open on 1 December', () => {
    for (const [date, reader, opening] of [
      ['2026-12-21', 2027, 2027], ['2027-10-31', 2027, 2027], ['2027-11-01', 2028, 2027],
      ['2027-11-30', 2028, 2027], ['2027-12-01', 2028, 2028], ['2028-06-01', 2028, 2028], ['2028-12-01', 2029, 2029],
    ] as const) {
      expect([date, readerSeason(day(date)), openingSeason(day(date))]).toEqual([date, reader, opening]);
    }
  });
  it('offers every season, the newest first, and knows which ones are over', () => {
    expect(seasons(day('2026-12-21'))).toEqual([2027, 2026]);
    expect(seasons(day('2028-02-01'))).toEqual([2028, 2027, 2026]);
    expect(seasonEnded(2027, day('2027-10-31'))).toBe(false);
    expect(seasonEnded(2027, day('2027-11-01'))).toBe(true);
    expect(seasonEnded(2026, day('2026-12-21'))).toBe(true);
  });
});

describe('season of a race', () => {
  it('comes from the ID or the date; everything else is the 2026 archive', () => {
    expect(['uci-2027-80539', 'confirmed-2028-1234567890abcdef1234', 'BG-RACE-123', 'uci-x'].map(seasonOfId)).toEqual([2027, 2028, 2026, 2026]);
    expect(['2028-04-02', '2026-04-02', '2025-12-31', ''].map(date => seasonOf({ date }))).toEqual([2028, 2026, 2026, 2026]);
  });
});

describe('published editions', () => {
  const feed = {
    schemaVersion: 1, races: { x: {} },
    confirmed2027: { b: { source2026Id: 'a' }, lone: { source2026Id: '' } },
    confirmed2028: { c: { source2026Id: 'b' }, loop: { source2026Id: 'loop' } },
  };
  it('are read from one season or from all of them', () => {
    expect(Object.keys(confirmedEditions(feed, 2027)!)).toEqual(['b', 'lone']);
    expect(Object.keys(confirmedEditions(feed)!)).toEqual(['b', 'lone', 'c', 'loop']);
    expect(confirmedEditions(feed, 2029)).toBeNull();
    for (const broken of [null, 'x', {}, { confirmed2027: null }, { confirmed2027Added: { x: 1 } }]) expect(confirmedEditions(broken)).toBeNull();
  });
  it('lead back to every earlier edition', () => {
    const editions = confirmedEditions(feed)!;
    expect(['c', 'b', 'lone', 'loop', 'unknown'].map(id => earlierEditions(editions, id))).toEqual([['b', 'a'], ['a'], [], [], []]);
  });
});

it('fills the season into page texts', () => {
  expect(forSeason('{season} dates; {season} archive', 2028)).toBe('2028 dates; 2028 archive');
});

it('no page names a season in its code or texts', () => {
  for (const file of ['src/routes/index.tsx', 'src/routes/race.$raceId.tsx', 'src/routes/season.tsx', 'src/routes/about.tsx', 'src/components/U19Map.tsx',
    'src/components/PushNotificationPanel.tsx', 'src/lib/push-client.ts', 'src/lib/dict/ui.ts', 'public/service-worker.js'])
    expect(readFileSync(file, 'utf8'), file).not.toMatch(/202[789]/);
});
