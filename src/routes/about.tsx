import { createFileRoute, Link } from '@tanstack/react-router';
import { SiteHeader } from '@/components/SiteHeader';
import { langFromSearch, langLinks, langSearch, useLang, validateLangSearch, withLang } from '@/lib/i18n';
import { tr, useT } from '@/lib/translate';
import { SITE_URL } from '@/lib/site';

export const Route = createFileRoute('/about')({
  validateSearch: validateLangSearch,
  head: ({ match }) => {
    const lang = langFromSearch(match.search);
    return {
      meta: [
        { title: tr('About & Methodology — Young Peloton', lang) },
        { name: 'description', content: tr('How Young Peloton collects, verifies and presents European U19 road cycling event information.', lang) },
        { property: 'og:url', content: SITE_URL + '/about' + (lang === 'en' ? '' : `?lang=${lang}`) },
      ],
      links: langLinks('/about', lang),
    };
  },
  component: About,
});

function About() {
  const t = useT();
  const { lang } = useLang();
  return <main className="min-h-screen bg-background text-foreground">
    <SiteHeader />
    <article className="mx-auto max-w-4xl space-y-7 px-5 py-12 leading-relaxed">
      <div><p className="text-sm font-semibold uppercase tracking-widest text-sky-700">{t('About the project')}</p><h1 className="mt-2 text-4xl font-bold">{t('Making junior cycling races easier to find')}</h1></div>
      <p>{t('Young Peloton is an independent European U19 cycling race discovery project designed for riders, coaches and clubs. The aim is to bring fragmented national calendar information into a searchable archive with links to original sources.')}</p>
      <section className="space-y-2"><h2 className="text-2xl font-semibold">{t('What the calendar includes')}</h2><p>{t('Entries reflect published source records. Inclusion is not proof of U19 eligibility, event format, date, race status or successful completion. Some records are unconfirmed, conditional, cancelled, merged or under review. Always consult the organizer before travel or registration.')}</p></section>
      <section className="space-y-2"><h2 className="text-2xl font-semibold">{t('Sources and verification')}</h2><p>{t('Race cards link to their original source and, where available, eligibility evidence. Labels distinguish confirmed U19 eligibility from conditional or unverified entries. Dates reflect the sourced calendar, not guaranteed event outcomes. Duplicate and merged source records are hidden by default, but can be viewed in the archive.')}</p><p>{t('Every race shows two labels: its U19 eligibility status and where its date comes from (the UCI calendar, an official source confirmed by the daily check, or an archived listing). Provisional dates are labelled as such.')}</p><p>{t('The 2026 season has ended; its archive is the source snapshot of October 22, 2026. Races of later seasons come from the official UCI junior calendar and from dates verified by daily checks of official sources. Map markers are approximate town, area or country centres, never guaranteed start coordinates.')}</p></section>
      <section className="space-y-2"><h2 className="text-2xl font-semibold">{t('Data corrections')}</h2><p>{t('If a race has an incorrect category, date, location or other details, report it with a public link to official evidence. Reports are published as GitHub issues, so a free GitHub account is needed to submit one.')}</p><Link to="/report" search={langSearch(lang)} className="font-medium text-sky-700 underline">{t('Report a correction with evidence')}</Link></section>
      <section className="space-y-2"><h2 className="text-2xl font-semibold">{t('Using the planner')}</h2><p>{t('You can filter by country, month, category, race type, U19 verification and date interval; save races directly in your current browser without an account; share race links; and export calendar or CSV files. Saved races do not synchronize between devices. Export a JSON backup from Saved races to move your list to another device or keep a copy before clearing browser data.')}</p></section>
      <a href={withLang('/', lang)} className="inline-block rounded-md bg-slate-900 px-5 py-3 font-medium text-white">{t('Back to race calendar')}</a>
    </article></main>;
}
