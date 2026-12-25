import { describe, expect, it } from 'vitest';
import { heightAt, raceCount, SAMPLES, seasonLandmarks, seasonMonths, seasonPosition, seasonSurface, seasonWeeks, surfacePath } from './season-profile';

const race = (date: string, enddate = date, name = 'Race') => ({ id: name + date, name, date, enddate, sex: 'M' });

describe('season profile', () => {
  it('covers the whole year in Monday to Sunday weeks', () => {
    const weeks = seasonWeeks([], 2027); // 1 January 2027 is a Friday
    expect([weeks[0]!.start, weeks[0]!.end]).toEqual(['2027-01-01', '2027-01-03']);
    expect([weeks[1]!.start, weeks[1]!.end]).toEqual(['2027-01-04', '2027-01-10']);
    expect(weeks.at(-1)!.end).toBe('2027-12-31');
    expect(weeks.every((w, i) => !i || w.at > weeks[i - 1]!.at)).toBe(true);
  });

  it('counts a race in every week and month it touches, like the list filters', () => {
    const races = [race('2027-04-11'), race('2027-04-29', '2027-05-04'), race('')];
    const weeks = seasonWeeks(races, 2027);
    expect(weeks.filter(w => w.count).map(w => [w.start, w.count])).toEqual([['2027-04-05', 1], ['2027-04-26', 1], ['2027-05-03', 1]]);
    expect(seasonMonths(races)).toEqual([0, 0, 0, 2, 1, 0, 0, 0, 0, 0, 0, 0]);
  });

  it('draws the busiest part of the season highest', () => {
    const surface = seasonSurface(seasonWeeks([race('2027-06-16'), race('2027-06-17'), race('2027-03-10')], 2027));
    expect(surface).toHaveLength(SAMPLES);
    expect(Math.max(...surface)).toBe(1);
    expect(heightAt(surface, seasonPosition('2027-06-16'))).toBeGreaterThan(heightAt(surface, seasonPosition('2027-03-10')));
    expect(heightAt(surface, 0)).toBeLessThan(0.01);
    expect(surfacePath(surface)).not.toContain('NaN');
  });

  it('stays flat without races', () => {
    expect(new Set(seasonSurface(seasonWeeks([], 2027)))).toEqual(new Set([0]));
  });

  it('finds the well-known races and keeps their labels apart', () => {
    const marks = seasonLandmarks([
      race('2027-04-11', '2027-04-11', 'Paris-Roubaix Juniors'), race('2027-09-07', '2027-09-11', 'Giro Della Lunigiana'),
      race('2027-08-24', '2027-09-05', 'UCI Road World Championships 2027 — Men Junior'), race('2027-04-12', '2027-04-12', 'E3 Saxo Classic'),
    ]);
    expect(marks.map(m => m.label)).toEqual(['Paris-Roubaix Juniors', 'World Championships', 'Giro della Lunigiana']);
  });

  it('uses the right plural', () => {
    expect([1, 2, 3, 5].map(n => raceCount(n, 'sl', 'sl-SI'))).toEqual(['1 dirka', '2 dirki', '3 dirke', '5 dirk']);
    expect([1, 2].map(n => raceCount(n, 'en', 'en-GB'))).toEqual(['1 race', '2 races']);
  });
});
