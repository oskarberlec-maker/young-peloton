import { Link } from '@tanstack/react-router';
import { langSearch, useCopy, useLang, type Translations } from '@/lib/i18n';
import { openingSeason } from '@/lib/season';

const COPY: Translations<{ scans: string; scansText: string; label: string; saved: string; about: string; report: string; note: (year: number) => string }> = {
  en: {
    scans: 'Daily source checks & scan history', scansText: 'Browse daily reports, source coverage and verified race updates.',
    label: 'Project information', saved: 'Saved on this device', about: 'About & methodology',
    report: 'Report incorrect race information',
    note: y => `Young Peloton · European U19 road cycling calendar · ${y} · Official event names remain in their published language`,
  },
  sl: {
    scans: 'Dnevni pregledi virov in zgodovina', scansText: 'Dnevna poročila, pokritost virov in preverjene posodobitve dirk.',
    label: 'Informacije o projektu', saved: 'Shranjeno na tej napravi', about: 'O projektu in metodologija',
    report: 'Prijavi napačen podatek o dirki',
    note: y => `Young Peloton · koledar evropskih cestnih dirk U19 · ${y} · Uradna imena dirk ostajajo v izvirnem jeziku`,
  },
  it: {
    scans: 'Controlli giornalieri delle fonti', scansText: 'Rapporti giornalieri, copertura delle fonti e aggiornamenti verificati.',
    label: 'Informazioni sul progetto', saved: 'Salvate su questo dispositivo', about: 'Chi siamo e metodologia',
    report: 'Segnala un’informazione errata',
    note: y => `Young Peloton · Calendario europeo del ciclismo su strada U19 · ${y} · I nomi ufficiali restano nella lingua originale`,
  },
  de: {
    scans: 'Tägliche Quellenprüfungen', scansText: 'Tägliche Berichte, Quellenabdeckung und geprüfte Rennaktualisierungen.',
    label: 'Projektinformationen', saved: 'Auf diesem Gerät gespeichert', about: 'Über uns & Methodik',
    report: 'Falsche Renninformation melden',
    note: y => `Young Peloton · Europäischer U19-Straßenradsportkalender · ${y} · Offizielle Rennnamen bleiben in der Originalsprache`,
  },
  fr: {
    scans: 'Contrôles quotidiens des sources', scansText: 'Rapports quotidiens, couverture des sources et mises à jour vérifiées.',
    label: 'Informations sur le projet', saved: 'Enregistrées sur cet appareil', about: 'À propos & méthodologie',
    report: 'Signaler une information erronée',
    note: y => `Young Peloton · Calendrier européen du cyclisme sur route U19 · ${y} · Les noms officiels restent dans leur langue d’origine`,
  },
};

/** Closes every page; the calendar passes the season it shows. */
export function SiteFooter({ year = openingSeason() }: { year?: number }) {
  const t = useCopy(COPY);
  const { lang } = useLang();
  const search = langSearch(lang);
  return <footer className="yp-footer">
    <div className="yp-wrap grid gap-x-12 gap-y-8 py-12 lg:grid-cols-[1fr_auto]">
      <div>
        <Link to="/scans" search={search} className="text-lg font-semibold">{t.scans}</Link>
        <p className="mt-2 max-w-[52ch]">{t.scansText}</p>
      </div>
      <nav aria-label={t.label} className="flex flex-col gap-1 [&_a]:inline-flex [&_a]:min-h-10 [&_a]:items-center">
        <Link to="/season" search={search}>{t.saved}</Link>
        <Link to="/about" search={search}>{t.about}</Link>
        <Link to="/report" search={search}>{t.report}</Link>
      </nav>
      <p className="text-sm text-white/75 lg:col-span-2">{t.note(year)}</p>
    </div>
  </footer>;
}
