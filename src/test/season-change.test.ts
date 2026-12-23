import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
vi.mock('@/lib/source-updates', async importOriginal => ({ ...await importOriginal<typeof import('@/lib/source-updates')>(), loadSourceUpdates: vi.fn() }));
import { UCI_2027_RACES } from '@/lib/uci-2027';

const last = { ...UCI_2027_RACES[0]!, id: 'confirmed-2027-1234567890abcdef1234', name: 'Another known race', source2026Id: 'old-id', sourceUpdatedAt: '2026-11-01T00:00:00Z' };
const next = { ...last, id: 'confirmed-2028-1234567890abcdef1234', date: '2028-02-27', enddate: '2028-02-27', source2026Id: last.id, sourceUpdatedAt: '2027-11-05T00:00:00Z' };

/** The calendar page on a given day, with a fresh server cache. */
async function open(date: string, feed: unknown) {
  vi.setSystemTime(new Date(date + 'T12:00:00Z'));
  vi.resetModules();
  const { loadSourceUpdates } = await import('@/lib/source-updates');
  vi.mocked(loadSourceUpdates).mockResolvedValue(feed);
  const { Route } = await import('@/routes/index');
  const load = Route.options.loader as unknown as () => Promise<{ season: number; races: { id: string; date: string }[]; complete: boolean }>;
  const head = Route.options.head as unknown as (ctx: unknown) => { meta: { title?: string; content?: string }[] };
  const data = await load();
  return { data, head: (lang: string) => JSON.stringify(head({ match: { search: { lang } }, loaderData: data }).meta) };
}

describe('the calendar in the next seasons', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => ({}) })));
  });
  afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

  const feed = { schemaVersion: 1, races: {}, confirmed2027: { [last.id]: last }, confirmed2028: { [next.id]: next } };

  it('stays on 2027 while the reader is still collecting 2028', async () => {
    const { data } = await open('2027-11-20', feed);
    expect(data.season).toBe(2027);
    expect(data.races).toHaveLength(UCI_2027_RACES.length + 1);
  });

  it('opens with 2028 from December, in every language', async () => {
    const { data, head } = await open('2027-12-01', feed);
    expect(data).toMatchObject({ season: 2028, complete: true });
    expect(data.races.map(r => r.id)).toEqual([next.id]);
    for (const lang of ['en', 'sl', 'it', 'de', 'fr']) {
      expect(head(lang)).toContain('2028');
      expect(head(lang)).not.toMatch(/2027|\{season\}/);
    }
  });

  it('never opens an empty season', async () => {
    const { data } = await open('2027-12-01', { schemaVersion: 1, races: {}, confirmed2027: { [last.id]: last }, confirmed2028: {} });
    expect(data).toMatchObject({ season: 2027, complete: true });
    expect((await open('2027-12-01', null)).data).toMatchObject({ season: 2027, complete: false });
  });

  it('is unchanged in the current season', async () => {
    const { data, head } = await open('2026-12-21', feed);
    expect(data.season).toBe(2027);
    expect(head('en')).toContain('European U19 Race Calendar 2027');
  });
});
