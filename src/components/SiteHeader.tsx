import { Link } from '@tanstack/react-router';
import { Bookmark, CalendarDays, List, MapPinned, type LucideIcon } from 'lucide-react';
import type { MouseEvent, ReactNode } from 'react';
import { InstallAppButton } from '@/components/InstallAppButton';
import { LanguageSwitcher, langSearch, useCopy, useLang, withLang as hrefWithLang, type Translations } from '@/lib/i18n';
import { useRacingSeason } from '@/lib/use-racing-season';

export type CalendarView = 'calendar' | 'month' | 'map';

const COPY: Translations<{ races: string; calendar: string; map: string; saved: string; home: string; nav: string }> = {
  en: { races: 'Races', calendar: 'Calendar', map: 'Map', saved: 'Saved', home: 'Young Peloton home', nav: 'Main navigation' },
  sl: { races: 'Dirke', calendar: 'Koledar', map: 'Zemljevid', saved: 'Shranjeno', home: 'Young Peloton – domov', nav: 'Glavna navigacija' },
  it: { races: 'Gare', calendar: 'Calendario', map: 'Mappa', saved: 'Salvate', home: 'Young Peloton – home', nav: 'Navigazione principale' },
  de: { races: 'Rennen', calendar: 'Kalender', map: 'Karte', saved: 'Gespeichert', home: 'Young Peloton – Startseite', nav: 'Hauptnavigation' },
  fr: { races: 'Courses', calendar: 'Calendrier', map: 'Carte', saved: 'Enregistrées', home: 'Young Peloton – accueil', nav: 'Navigation principale' },
};

const VIEW_HREF: Record<CalendarView, string> = { calendar: '/', month: '/?view=month', map: '/?view=map' };

/** The YP mark of the app icon, without its square. */
const Mark = () => <svg viewBox="207 410 839 435" fill="currentColor" aria-hidden="true">
  <path d="M207 410H341L438 548L542 410H679L497 656V845H380V656Z" />
  <path d="M720 410H934C1005 410 1046 461 1046 545V566C1046 641 999 697 935 697H745V845H630V598H895C918 598 930 578 930 551C930 529 920 513 906 513H647Z" />
</svg>;

/**
 * Shared page header: the sky with the page title (`children`) and, on the ground below it, the navigation,
 * which stays at the top of the screen (at the bottom on phones). Views are real links (they can be opened in a
 * new tab or shared); on the calendar page a plain click switches the view in place via onView.
 */
export function SiteHeader({ active, onView, children }: { active?: CalendarView | 'saved'; onView?: (view: CalendarView) => void; children?: ReactNode }) {
  const t = useCopy(COPY);
  const { lang } = useLang();
  const { saved } = useRacingSeason();
  const withLang = (href: string) => hrefWithLang(href, lang);
  const click = (view: CalendarView) => (e: MouseEvent<HTMLAnchorElement>) => {
    if (!onView || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    onView(view);
  };
  const item = (view: CalendarView, label: string, Icon: LucideIcon) => (
    <a href={withLang(VIEW_HREF[view])} onClick={click(view)} aria-current={active === view ? 'page' : undefined} className="yp-nav-link">
      <Icon size={21} aria-hidden="true" />{label}
    </a>
  );
  return <>
    <header className="yp-sky">
      <div className="yp-wrap yp-top">
        <a href={withLang('/')} className="yp-wordmark" aria-label={t.home}>
          <Mark /><span><span>Young</span><span>Peloton</span></span>
        </a>
        <div className="flex items-center"><InstallAppButton /><LanguageSwitcher /></div>
      </div>
      {children}
    </header>
    <nav className="yp-nav" aria-label={t.nav}>
      <div className="yp-wrap yp-nav-list">
        {item('calendar', t.races, List)}
        {item('month', t.calendar, CalendarDays)}
        {item('map', t.map, MapPinned)}
        <Link to="/season" search={langSearch(lang)} aria-current={active === 'saved' ? 'page' : undefined} className="yp-nav-link sm:ml-auto">
          <Bookmark size={21} aria-hidden="true" />{t.saved}<span className="yp-nav-count" data-empty={saved.length ? undefined : ''}>{saved.length}</span>
        </Link>
      </div>
    </nav>
  </>;
}
