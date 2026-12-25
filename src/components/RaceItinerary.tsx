import { Link } from '@tanstack/react-router';
import { Bookmark } from 'lucide-react';
import { Fragment, useMemo, type ReactNode } from 'react';
import { countryLabel, niceDate, type U19Race } from '@/lib/u19-data';
import { countrySticker } from '@/lib/country-sticker';
import { displayRaceName } from '@/lib/race-name';
import { getRaceLevel } from '@/lib/race-level';
import { raceCount } from '@/lib/season-profile';
import { langSearch, useLang } from '@/lib/i18n';
import { raceCategory, raceLevelText, racePlace, raceType, useT } from '@/lib/translate';
import { RaceStatusBadges } from '@/components/RaceStatusBadges';

/** The oval sticker from the back of a team car. The country is always written next to it. */
export function CountrySticker({ code }: { code: string }) {
  return <span className="yp-sticker" aria-hidden="true">{countrySticker(code)}</span>;
}

export function LevelMark({ race }: { race: U19Race }) {
  const { lang } = useLang();
  const level = raceLevelText(getRaceLevel(race), lang);
  return <span className="yp-level" data-level={level.level} title={level.basis}>{level.label}</span>;
}

/** Races as the itinerary of a road book: one date in the margin, all its races beside it. */
export function RaceItinerary({ races, all, saved, onToggle, returnTo, onOpen, extra, months: showMonths = true }: {
  races: U19Race[];
  /** The complete list when `races` is one page of it; month totals come from here. */
  all?: U19Race[];
  saved: string[];
  onToggle: (race: U19Race) => void;
  returnTo?: string | undefined;
  onOpen?: () => void;
  extra?: (race: U19Race) => ReactNode;
  /** Month headings; off where the page already names the day. */
  months?: boolean;
}) {
  const t = useT();
  const { lang, locale } = useLang();
  const totals = useMemo(() => {
    const map = new Map<string, number>();
    for (const r of all ?? races) map.set(r.date.slice(0, 7), (map.get(r.date.slice(0, 7)) ?? 0) + 1);
    return map;
  }, [all, races]);
  const months = useMemo(() => {
    const result = new Map<string, Map<string, U19Race[]>>();
    for (const r of races) {
      const days = result.get(r.date.slice(0, 7)) ?? new Map<string, U19Race[]>();
      result.set(r.date.slice(0, 7), days.set(r.date, [...(days.get(r.date) ?? []), r]));
    }
    return [...result];
  }, [races]);

  const part = (date: string, options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat(locale, { ...options, timeZone: 'UTC' }).format(new Date(`${date}T12:00:00Z`));
  const day = (date: string) => niceDate(date, locale, t('Date unconfirmed'));
  const search = { ...(returnTo ? { returnTo } : {}), ...langSearch(lang) };

  return <div className="yp-itinerary">
    {months.map(([month, days]) => <Fragment key={month}>
      {showMonths && <div className="yp-month">
        <h3>{month ? part(`${month}-15`, { month: 'long', year: 'numeric' }) : t('Date unconfirmed')}</h3>
        <span>{raceCount(totals.get(month) ?? 0, lang, locale)}</span>
      </div>}
      {[...days].map(([date, list]) => <section key={date} className="yp-day" aria-label={day(date)}>
        <div className="yp-day-date" aria-hidden="true">{date ? <>
          <span className="yp-day-number">{Number(date.slice(8))}</span>
          <span className="yp-day-name">{part(date, { weekday: 'short' })}<br />{part(date, { month: 'short' })}</span>
        </> : '–'}</div>
        <ul>{list.map(r => {
          const isSaved = saved.includes(r.id);
          const name = displayRaceName(r.name);
          return <li key={r.id} className="yp-row" data-state={r.state}>
            <CountrySticker code={r.countryCode} />
            <div className="yp-row-main">
              <h4><Link to="/race/$raceId" params={{ raceId: r.id }} search={search} onClick={onOpen}>{name}</Link></h4>
              <p>{[racePlace(r.place, lang), countryLabel(r.countryCode, r.country, lang)].filter(Boolean).join(', ')}
                {r.enddate > r.date && <span className="yp-until"> · {day(r.date)} – {day(r.enddate)}</span>}</p>
              {extra?.(r)}
            </div>
            <div className="yp-row-facts">
              <p><span>{[raceType(r.type, lang), raceCategory(r.sex, lang) || t('Category unconfirmed')].filter(Boolean).join(', ')}</span><LevelMark race={r} /></p>
              <RaceStatusBadges race={r} />
            </div>
            <button type="button" className="yp-save" aria-pressed={isSaved} aria-label={`${isSaved ? t('Remove saved race') : t('Save race')}: ${name}`} onClick={() => onToggle(r)}>
              <Bookmark size={18} aria-hidden="true" /><span>{isSaved ? t('Saved') : t('Save')}</span>
            </button>
          </li>;
        })}</ul>
      </section>)}
    </Fragment>)}
  </div>;
}
