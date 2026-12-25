import { Link } from '@tanstack/react-router';
import { useEffect, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from 'react';
import type { U19Race } from '@/lib/u19-data';
import { displayRaceName } from '@/lib/race-name';
import { getRaceLevel } from '@/lib/race-level';
import { langSearch, useCopy, useLang, type Translations } from '@/lib/i18n';
import { ridePeloton } from '@/lib/peloton';
import { GROUND, RISE, heightAt, raceCount, seasonLandmarks, seasonMonths, seasonPosition, seasonSurface, seasonWeeks, surfacePath, weekLines } from '@/lib/season-profile';

const COPY: Translations<{ label: string; show: string }> = {
  en: { label: 'Season profile: choose a week', show: 'Show these races' },
  sl: { label: 'Profil sezone: izberi teden', show: 'Pokaži te dirke' },
  it: { label: 'Profilo della stagione: scegli una settimana', show: 'Mostra queste gare' },
  de: { label: 'Saisonprofil: Woche auswählen', show: 'Diese Rennen zeigen' },
  fr: { label: 'Profil de la saison : choisis une semaine', show: 'Voir ces courses' },
};

/** A flag near the end of the year flies to the left, so that the screen does not cut it off. */
const side = (at: number, turn = 0.95) => at > turn ? 'left' : 'right';
const percent = (share: number) => `${(share * 100).toFixed(2)}%`;
const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const monthNames = (locale: string, month: 'short' | 'narrow' | 'long') => Array.from({ length: 12 }, (_, i) =>
  new Intl.DateTimeFormat(locale, { month, timeZone: 'UTC' }).format(new Date(Date.UTC(2027, i, 15))).replace('.', ''));

/** A phone has a quarter of the width, so its hills are smoothed over more weeks. */
function useNarrow() {
  const [narrow, setNarrow] = useState(false);
  useEffect(() => {
    const query = window.matchMedia('(max-width: 639px)');
    const update = () => setNarrow(query.matches);
    update();
    query.addEventListener('change', update);
    return () => query.removeEventListener('change', update);
  }, []);
  return narrow;
}

/** Terrain and riders. When the season changes, the hills move to their new height. */
function Terrain({ surface }: { surface: number[] }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const path = useRef<SVGPathElement>(null);
  const lines = useRef<SVGPathElement>(null);
  const mounted = useRef(0);
  const shown = useRef(surface);

  useEffect(() => { mounted.current = performance.now(); }, []);
  useEffect(() => canvas.current ? ridePeloton(canvas.current, () => shown.current, reducedMotion()) : undefined, []);
  useEffect(() => {
    if (shown.current === surface) return;
    const from = shown.current, started = performance.now();
    // The first change only fits the hills to the screen; later ones are another season.
    const duration = reducedMotion() || started - mounted.current < 400 ? 0 : 900;
    let frame = 0;
    const move = (now: number) => {
      const t = duration ? Math.min(1, Math.max(0, now - started) / duration) : 1;
      const eased = 1 - (1 - t) ** 4;
      shown.current = t < 1 ? surface.map((h, i) => from[i]! + (h - from[i]!) * eased) : surface;
      path.current?.setAttribute('d', surfacePath(shown.current));
      lines.current?.setAttribute('d', weekLines(shown.current));
      if (t < 1) frame = requestAnimationFrame(move);
    };
    frame = requestAnimationFrame(move);
    return () => cancelAnimationFrame(frame);
  }, [surface]);

  // The path is drawn once here and then only by the effect above.
  const [initial] = useState(() => [surfacePath(surface), weekLines(surface)]);
  return <>
    <svg className="yp-terrain" viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden="true"><path ref={path} d={initial[0]} /><path ref={lines} className="yp-weeks" d={initial[1]} /></svg>
    <canvas ref={canvas} className="yp-riders" aria-hidden="true" />
  </>;
}

/** Weekly races of the 2027 season in December 2026: the landscape behind the titles of the other pages. */
const RIDGE = [0, 0, 4, 5, 2, 3, 12, 19, 22, 32, 40, 29, 19, 37, 31, 27, 38, 32, 44, 32, 35, 30, 38, 26, 31, 45, 25, 21, 17, 30, 21, 26, 25, 30, 32, 18, 23, 24, 18, 15, 5, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
  .map((count, i) => ({ count, at: (i + 0.5) / 53 }));
const RIDGE_SURFACE = seasonSurface(RIDGE);
const RIDGE_NARROW = seasonSurface(RIDGE, 0.036);

/** A low version of the profile for page headers; `date` plants the flag of one race. */
export function SeasonRidge({ date }: { date?: string | undefined }) {
  const at = date && /^\d{4}-\d{2}-\d{2}$/.test(date) ? seasonPosition(date) : null;
  const surface = useNarrow() ? RIDGE_NARROW : RIDGE_SURFACE;
  return <div className="yp-profile yp-profile-low" aria-hidden="true">
    <Terrain surface={surface} />
    {at !== null && <div className="yp-flag" data-side={side(at)} style={{ left: percent(at), bottom: percent(GROUND + RISE * heightAt(surface, at)) }} />}
  </div>;
}

export function SeasonProfile({ races, year, next, onWeek, onMonth }: {
  races: U19Race[]; year: number;
  /** The first race still to come; the flag marks its date until another week is chosen. */
  next?: U19Race | undefined;
  onWeek: (from: string, to: string) => void;
  onMonth: (month: number) => void;
}) {
  const t = useCopy(COPY);
  const { lang, locale } = useLang();
  const box = useRef<HTMLDivElement>(null);
  const [week, setWeek] = useState<number | null>(null);
  useEffect(() => setWeek(null), [year]);

  const weeks = useMemo(() => seasonWeeks(races, year), [races, year]);
  const narrow = useNarrow();
  const surface = useMemo(() => seasonSurface(weeks, narrow ? 0.036 : undefined), [weeks, narrow]);
  const months = useMemo(() => seasonMonths(races), [races]);
  const landmarks = useMemo(() => seasonLandmarks(races), [races]);
  const names = useMemo(() => ({ short: monthNames(locale, 'short'), narrow: monthNames(locale, 'narrow'), long: monthNames(locale, 'long') }), [locale]);
  const nextWeek = Math.max(0, next ? weeks.findIndex(w => next.date <= w.end) : 0);

  const chosen = week === null ? undefined : weeks[week];
  const range = (w: { start: string; end: string }) =>
    new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'long', timeZone: 'UTC' }).formatRange(new Date(w.start), new Date(w.end));
  /** The best-known race of the chosen week. */
  const highlight = useMemo(() => {
    if (!chosen) return undefined;
    const rank = { uci: 0, national: 1, regional: 2, unverified: 3 };
    return races.filter(r => r.date <= chosen.end && (r.enddate || r.date) >= chosen.start)
      .sort((a, b) => rank[getRaceLevel(a).level] - rank[getRaceLevel(b).level])[0];
  }, [races, chosen]);

  const weekAt = (clientX: number) => {
    const area = box.current!.getBoundingClientRect(), x = (clientX - area.left) / area.width;
    return weeks.reduce((best, w, i) => Math.abs(w.at - x) < Math.abs(weeks[best]!.at - x) ? i : best, 0);
  };
  const follow = (e: PointerEvent) => { if (!(e.target as Element).closest('.yp-readout')) setWeek(weekAt(e.clientX)); };
  const open = (i: number) => { const w = weeks[i]; if (w?.count) onWeek(w.start, w.end); };
  const flagAt = (at: number): CSSProperties => ({ left: percent(at), bottom: percent(GROUND + RISE * heightAt(surface, at)) });
  const keys = (e: KeyboardEvent) => { if (e.key === 'Enter' && week !== null) open(week); };

  return <div ref={box} className="yp-profile" onPointerMove={follow} onPointerDown={follow}
    onPointerLeave={e => { if (e.pointerType === 'mouse') setWeek(null); }}
    onClick={e => {
      // A finger first chooses the week and then presses the button; a mouse is already pointing at it.
      if ((e.nativeEvent as unknown as globalThis.PointerEvent).pointerType === 'mouse' && !(e.target as Element).closest('a,button,input')) open(weekAt(e.clientX));
    }}>
    <Terrain surface={surface} />
    <input type="range" className="yp-scrub" min={0} max={weeks.length - 1} value={week ?? nextWeek} aria-label={t.label}
      aria-valuetext={chosen && `${range(chosen)}: ${raceCount(chosen.count, lang, locale)}`}
      onChange={e => setWeek(Number(e.target.value))} onFocus={e => { if (e.target.matches(':focus-visible')) setWeek(w => w ?? nextWeek); }} onKeyDown={keys} />

    <ul className="yp-landmarks">
      {landmarks.map(mark => {
        const height = RISE * heightAt(surface, mark.at);
        // Only where the mountain is tall enough to carry the name (the box is 360 px high on wide screens).
        return height * 360 - 22 > mark.label.length * 5.7
          ? <li key={mark.id} style={{ left: percent(mark.at), bottom: percent(GROUND), height: percent(height) }}>
            <Link to="/race/$raceId" params={{ raceId: mark.id }} search={langSearch(lang)}>{mark.label}</Link></li>
          : null;
      })}
    </ul>

    {!chosen && next && <div className="yp-flag" data-side={side(seasonPosition(next.date))} aria-hidden="true" style={flagAt(seasonPosition(next.date))} />}
    {chosen && <div className="yp-flag yp-flag-open" data-side={side(chosen.at, 0.55)} style={flagAt(chosen.at)}>
      <button type="button" className="yp-readout" disabled={!chosen.count} onClick={() => onWeek(chosen.start, chosen.end)}
        aria-label={`${t.show}: ${range(chosen)}, ${raceCount(chosen.count, lang, locale)}`} style={{ '--at': chosen.at } as CSSProperties}>
        <span className="yp-readout-week">{range(chosen)}<strong>{raceCount(chosen.count, lang, locale)}</strong></span>
        {highlight && <span className="yp-readout-race">{displayRaceName(highlight.name)}</span>}
      </button>
    </div>}

    <ol className="yp-months">
      {months.map((count, i) => <li key={i} style={{ left: percent(seasonPosition(`${year}-${String(i + 1).padStart(2, '0')}-01`)), width: percent(1 / 12) }}>
        <button type="button" disabled={!count} onClick={() => onMonth(i + 1)} aria-label={`${names.long[i]}: ${raceCount(count, lang, locale)}`}>
          <span className="yp-month-short">{names.short[i]}</span><span className="yp-month-narrow">{names.narrow[i]}</span>
          <span className="yp-month-count">{count > 0 ? count.toLocaleString(locale) : ''}</span>
        </button>
      </li>)}
    </ol>
  </div>;
}
