import { createFileRoute, Link } from '@tanstack/react-router';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowDownToLine, CalendarDays, ListFilter, RotateCcw } from 'lucide-react';
import { U19Map } from '@/components/U19Map';
import { CountryEntryGuide } from '@/components/CountryEntryGuide';
import { RaceMonthCalendar } from '@/components/RaceMonthCalendar';
import { MultiRaceFilter } from '@/components/MultiRaceFilter';
import { SiteFooter } from '@/components/SiteFooter';
import { SiteHeader, type CalendarView } from '@/components/SiteHeader';
import { getRaceLevel, LEVEL_OPTIONS, type RaceLevel } from '@/lib/race-level';
import { categoryIncludes, englishCategory, englishRaceType, englishConfirmation, englishRaceNote } from '@/lib/u19-english';
import { bundledSeason, countryLabel, loadU19Races, visibleRace, type RaceManifest, type U19Race } from '@/lib/u19-data';
import { raceCategory, raceConfirmation, raceLevelText, raceNote, racePlace, raceType, tr } from '@/lib/translate';
import { displayRaceName } from '@/lib/race-name';
import { DATE_LABEL, ELIGIBILITY_LABEL, OPEN_LABEL, YOUTH_LABEL, dateStatus, eligibilityStatus, isOpenRace, isYouthRace } from '@/lib/race-status';
import { RaceStatusLegend } from '@/components/RaceStatusBadges';
import { RaceItinerary } from '@/components/RaceItinerary';
import { SeasonProfile } from '@/components/SeasonProfile';
import { raceCount } from '@/lib/season-profile';
import { useRacingSeason } from '@/lib/use-racing-season';
import { downloadIcs } from '@/lib/race-calendar';
import { ENTRY_OPTIONS, entryLabel, getRaceEntry, matchesEntry } from '@/lib/race-entry';
import { raceDetailUrl, safeCalendarReturn } from '@/lib/race-navigation';
import { langFromSearch, langLinks, langSearch, useLang, type Lang, type Translations } from '@/lib/i18n';
import { ARCHIVE_SEASON, FIRST_SEASON, forSeason, openingSeason, seasonEnded, seasonOf, seasons } from '@/lib/season';
import { SITE_URL } from '@/lib/site';

/* ------------------------------------------------------------------ */
/* Page copy (all interface languages); {season} is filled by forSeason  */
/* ------------------------------------------------------------------ */

type Copy = {
  metaTitle: string; metaDescription: string; ogTitle: string;
  heroA: string; heroB: string; heroText: string;
  heroNote: string;
  nextRace: string; profileHelp: string; profileTotal: (races: string, countries: string) => string;
  couldNotLoad: string; retry: string; loadingSeason: string; loadingParts: (done: number, total: number) => string;
  season: string; archive: string; current: string; known: string;
  backToRace: string; showingLinked: string; linkMissing: string; showAll: string;
  headingList: string; headingMonth: string; headingMap: string;
  mapLinked: string; mapAll: string; exportIcs: string;
  advancedShow: string; advancedHide: string;
  search: string; searchPlaceholder: string; countries: string; months: string; categories: string;
  entryMethod: string; raceLevel: string; verification: string; raceState: string; from: string; until: string; raceTypes: string;
  men: string; women: string; active: string; cancelled: string; merged: string;
  statuses: Record<'confirmed' | 'conditional' | 'review' | 'no', string>;
  types: Record<'road' | 'time trial' | 'stage' | 'criterium' | 'hill climb', string>;
  levels: Record<RaceLevel, string>;
  entries: Record<string, string>;
  upcomingOnly: string; savedRaces: (n: number) => string; showArchived: (n: number) => string; reset: string;
  showing: (a: number, b: number, total: string) => string; perPage: string;
  note: string; noResults: string; previous: string; next: string; pageOf: (p: number, n: number) => string;
  notesTitle: string;
  notes: (m: RaceManifest, year: number, ended: boolean) => string;
  pagesLabel: string;
};

const COPY: Translations<Copy> = {
  en: {
    metaTitle: 'Young Peloton — European U19 Race Calendar {season}',
    metaDescription: 'European junior (U19) road cycling races in {season}: dates, official sources, U19 and date confirmation labels, and an interactive map. The archive of past seasons is included.',
    ogTitle: 'Young Peloton — European U19 Race Calendar',
    heroA: 'Find your next', heroB: 'U19 cycling race', heroText: 'Search European junior cycling events by country, date and race type. Compare verified race information and plan your season in one place.',
    heroNote: 'Race information is sourced from event listings. Always confirm entry details with the organiser.',
    nextRace: 'Next race',
    profileHelp: 'The higher the climb, the more races that week. Move along the season and pick a week or a month.',
    profileTotal: (races, countries) => `${races} in ${countries} countries and regions.`,
    couldNotLoad: 'Could not load races.', retry: 'Retry', loadingSeason: 'Loading season…', loadingParts: (d, t) => `Loading races ${d} of ${t}…`,
    season: 'Season', archive: '{season} archive', current: '{season} season', known: 'Known European races with officially published {season} dates.',
    backToRace: '← Back to race details', showingLinked: 'Showing linked race:', linkMissing: 'This race link is not in the current archive.', showAll: 'Show all races',
    headingList: 'Find a race', headingMonth: 'Monthly race calendar', headingMap: 'Racing across Europe',
    mapLinked: 'Location of the selected race.', mapAll: 'All distinct races in this season, including labelled cancellations. List filters do not apply to this map.',
    exportIcs: 'Export calendar (.ics)',
    advancedShow: 'Advanced filters', advancedHide: 'Hide advanced filters',
    search: 'Search name or place', searchPlaceholder: 'Race, town, region…', countries: 'Countries', months: 'Months', categories: 'Categories',
    entryMethod: 'Entry method', raceLevel: 'Race level', verification: 'U19 verification', raceState: 'Race state', from: 'From', until: 'Until', raceTypes: 'Race types',
    men: 'Men', women: 'Women', active: 'Active', cancelled: 'Cancelled', merged: 'Merged / archived',
    statuses: { confirmed: 'U19 confirmed', conditional: 'Conditional U19', review: 'Needs review', no: 'U19 not confirmed' },
    types: { road: 'Road race', 'time trial': 'Time trial', stage: 'Stage race', criterium: 'Criterium', 'hill climb': 'Hill climb' },
    levels: { uci: 'UCI / international', national: 'National', regional: 'Regional', unverified: 'Level not verified' },
    entries: { individual: 'Individual entry', team: 'Club / team entry', invitation: 'Invitation only', unknown: 'Entry not confirmed' },
    upcomingOnly: 'Upcoming only', savedRaces: n => `Saved races (${n})`, showArchived: n => `Show archived merged / duplicate source records (${n})`, reset: 'Reset filters',
    showing: (a, b, t) => `Showing ${a}–${b} of ${t} races`, perPage: 'Races per page',
    note: '{season} dates come from official sources. Daily checks look for confirmed {season} dates of known races; last year’s dates are never reused. Dates may change. Each competition appears once. Registration deadlines, distances and elevation are not yet verified.',
    noResults: 'No races match these filters. Try a different date, country or verification status.', previous: 'Previous', next: 'Next', pageOf: (p, n) => `Page ${p} of ${n}`,
    notesTitle: 'Source and verification notes.',
    notes: (m, y, ended) => `${y === ARCHIVE_SEASON ? `The 2026 season has ended. This archive is the source snapshot of ${m.asOf}; corrections published after that date may be missing.` : ended ? `The ${y} season has ended. Its races stay listed with the dates their official sources published.` : `${y} races come from the official UCI junior calendar and from dates verified by daily checks of official sources. More races appear as organisers publish their dates.`} Dates are those listed in the source archive, not confirmed event outcomes; ${m.missingDates} entries have no exact date. U19 participation is not verified for every event. Cancelled races stay listed and labelled. ${m.mergedRecords} merged and ${m.semanticDuplicateRecords} duplicate source records are hidden by default to prevent double counting. Map positions are approximate settlement, area or country centres, not start coordinates. 2026 levels follow the Young Peloton classification workbook, UCI levels of later seasons follow the official UCI calendar; other levels remain unverified.`,
    pagesLabel: 'Pages',
  },
  sl: {
    metaTitle: 'Young Peloton — koledar evropskih dirk U19 {season}',
    metaDescription: 'Evropske mladinske (U19) cestne kolesarske dirke v letu {season}: datumi, uradni viri, oznake potrditve U19 in datuma ter interaktivni zemljevid. Vključen je arhiv preteklih sezon.',
    ogTitle: 'Young Peloton — koledar evropskih dirk U19',
    heroA: 'Najdi svojo naslednjo', heroB: 'kolesarsko dirko U19', heroText: 'Išči evropske mladinske kolesarske dirke po državi, datumu in vrsti dirke. Primerjaj preverjene podatke in načrtuj sezono na enem mestu.',
    heroNote: 'Podatki o dirkah so iz objavljenih razpisov. Pogoje prijave vedno preveri pri organizatorju.',
    nextRace: 'Naslednja dirka',
    profileHelp: 'Višji ko je klanec, več je dirk v tistem tednu. Zapelji se po sezoni in izberi teden ali mesec.',
    profileTotal: (races, countries) => `${races}, držav in regij: ${countries}.`,
    couldNotLoad: 'Dirk ni bilo mogoče naložiti.', retry: 'Poskusi znova', loadingSeason: 'Nalaganje sezone…', loadingParts: (d, t) => `Nalaganje dirk ${d} od ${t}…`,
    season: 'Sezona', archive: 'Arhiv {season}', current: 'Sezona {season}', known: 'Znane evropske dirke z uradno objavljenimi datumi za {season}.',
    backToRace: '← Nazaj na podrobnosti dirke', showingLinked: 'Prikazana povezana dirka:', linkMissing: 'Te dirke ni v trenutnem arhivu.', showAll: 'Prikaži vse dirke',
    headingList: 'Poišči dirko', headingMonth: 'Mesečni koledar dirk', headingMap: 'Dirke po Evropi',
    mapLinked: 'Lokacija izbrane dirke.', mapAll: 'Vse različne dirke v tej sezoni, vključno z označenimi odpovedmi. Filtri seznama na zemljevidu ne veljajo.',
    exportIcs: 'Izvozi koledar (.ics)',
    advancedShow: 'Napredni filtri', advancedHide: 'Skrij napredne filtre',
    search: 'Išči ime ali kraj', searchPlaceholder: 'Dirka, kraj, regija…', countries: 'Države', months: 'Meseci', categories: 'Kategorije',
    entryMethod: 'Način prijave', raceLevel: 'Raven dirke', verification: 'Potrditev U19', raceState: 'Stanje dirke', from: 'Od', until: 'Do', raceTypes: 'Vrste dirk',
    men: 'Moški', women: 'Ženske', active: 'Aktivna', cancelled: 'Odpovedana', merged: 'Združena / arhivirana',
    statuses: { confirmed: 'U19 potrjeno', conditional: 'U19 pogojno', review: 'Potrebuje pregled', no: 'U19 ni potrjeno' },
    types: { road: 'Cestna dirka', 'time trial': 'Kronometer', stage: 'Etapna dirka', criterium: 'Kriterij', 'hill climb': 'Gorski vzpon' },
    levels: { uci: 'UCI / mednarodna', national: 'Državna', regional: 'Regionalna', unverified: 'Raven ni preverjena' },
    entries: { individual: 'Posamična prijava', team: 'Prijava kluba / ekipe', invitation: 'Samo na povabilo', unknown: 'Prijava ni potrjena' },
    upcomingOnly: 'Samo prihajajoče', savedRaces: n => `Shranjene dirke (${n})`, showArchived: n => `Prikaži arhivirane združene / podvojene zapise (${n})`, reset: 'Ponastavi filtre',
    showing: (a, b, t) => `Prikazano ${a}–${b} od ${t} dirk`, perPage: 'Dirk na stran',
    note: 'Datumi za {season} so iz uradnih virov. Dnevni pregledi iščejo potrjene datume znanih dirk; lanskih datumov nikoli ne prepisujemo. Datumi se lahko spremenijo. Vsako tekmovanje je navedeno enkrat. Roki prijav, dolžine in višinci še niso preverjeni.',
    noResults: 'Nobena dirka ne ustreza filtrom. Poskusi z drugim datumom, državo ali stopnjo potrditve.', previous: 'Prejšnja', next: 'Naslednja', pageOf: (p, n) => `Stran ${p} od ${n}`,
    notesTitle: 'Opombe o virih in preverjanju.',
    notes: (m, y, ended) => `${y === ARCHIVE_SEASON ? `Sezona 2026 je končana. Arhiv je posnetek virov z dne ${m.asOf}; popravki, objavljeni pozneje, morda manjkajo.` : ended ? `Sezona ${y} je končana. Njene dirke ostanejo na seznamu z datumi, ki so jih objavili uradni viri.` : `Dirke ${y} so iz uradnega UCI mladinskega koledarja in iz datumov, ki jih vsak dan preverjamo v uradnih virih. Nove dirke se pojavijo, ko organizatorji objavijo datume.`} Datumi so taki, kot jih navaja arhiv virov, in ne potrjujejo izvedbe; ${m.missingDates} zapisov nima točnega datuma. Udeležba U19 ni preverjena za vsako dirko. Odpovedane dirke ostanejo na seznamu in so označene. ${m.mergedRecords} združenih in ${m.semanticDuplicateRecords} podvojenih zapisov je privzeto skritih, da se ne štejejo dvakrat. Položaji na zemljevidu so približna središča krajev, območij ali držav, ne startne točke. Ravni za 2026 sledijo klasifikaciji Young Peloton, ravni UCI poznejših sezon uradnemu koledarju UCI; ostale ravni niso preverjene.`,
    pagesLabel: 'Strani',
  },
  it: {
    metaTitle: 'Young Peloton — Calendario europeo gare U19 {season}',
    metaDescription: 'Gare europee di ciclismo su strada juniores (U19) nel {season}: date, fonti ufficiali, indicazione della conferma U19 e della data e mappa interattiva. Incluso l’archivio delle stagioni passate.',
    ogTitle: 'Young Peloton — Calendario europeo gare U19',
    heroA: 'Trova la tua prossima', heroB: 'gara ciclistica U19', heroText: 'Cerca le gare ciclistiche juniores europee per paese, data e tipo di gara. Confronta informazioni verificate e pianifica la stagione in un unico posto.',
    heroNote: 'Le informazioni provengono dai calendari degli eventi. Verifica sempre le iscrizioni con l’organizzatore.',
    nextRace: 'Prossima gara',
    profileHelp: 'Più alta è la salita, più gare ci sono in quella settimana. Percorri la stagione e scegli una settimana o un mese.',
    profileTotal: (races, countries) => `${races} in ${countries} paesi e regioni.`,
    couldNotLoad: 'Impossibile caricare le gare.', retry: 'Riprova', loadingSeason: 'Caricamento stagione…', loadingParts: (d, t) => `Caricamento gare ${d} di ${t}…`,
    season: 'Stagione', archive: 'Archivio {season}', current: 'Stagione {season}', known: 'Gare europee note con date {season} pubblicate ufficialmente.',
    backToRace: '← Torna ai dettagli della gara', showingLinked: 'Gara collegata:', linkMissing: 'Questa gara non è nell’archivio attuale.', showAll: 'Mostra tutte le gare',
    headingList: 'Trova una gara', headingMonth: 'Calendario mensile', headingMap: 'Gare in tutta Europa',
    mapLinked: 'Posizione della gara selezionata.', mapAll: 'Tutte le gare distinte della stagione, comprese le cancellazioni indicate. I filtri dell’elenco non si applicano alla mappa.',
    exportIcs: 'Esporta calendario (.ics)',
    advancedShow: 'Filtri avanzati', advancedHide: 'Nascondi filtri avanzati',
    search: 'Cerca nome o località', searchPlaceholder: 'Gara, città, regione…', countries: 'Paesi', months: 'Mesi', categories: 'Categorie',
    entryMethod: 'Modalità d’iscrizione', raceLevel: 'Livello gara', verification: 'Verifica U19', raceState: 'Stato gara', from: 'Dal', until: 'Al', raceTypes: 'Tipi di gara',
    men: 'Uomini', women: 'Donne', active: 'Attiva', cancelled: 'Annullata', merged: 'Unita / archiviata',
    statuses: { confirmed: 'U19 confermata', conditional: 'U19 condizionata', review: 'Da verificare', no: 'U19 non confermata' },
    types: { road: 'Gara in linea', 'time trial': 'Cronometro', stage: 'Corsa a tappe', criterium: 'Criterium', 'hill climb': 'Cronoscalata' },
    levels: { uci: 'UCI / internazionale', national: 'Nazionale', regional: 'Regionale', unverified: 'Livello non verificato' },
    entries: { individual: 'Iscrizione individuale', team: 'Iscrizione di club / squadra', invitation: 'Solo su invito', unknown: 'Iscrizione non confermata' },
    upcomingOnly: 'Solo prossime', savedRaces: n => `Gare salvate (${n})`, showArchived: n => `Mostra record archiviati uniti / duplicati (${n})`, reset: 'Azzera filtri',
    showing: (a, b, t) => `Gare ${a}–${b} di ${t}`, perPage: 'Gare per pagina',
    note: 'Le date {season} provengono da fonti ufficiali. Controlli giornalieri cercano date {season} confermate; le date dell’anno precedente non vengono mai riutilizzate. Le date possono cambiare. Ogni gara appare una sola volta. Scadenze d’iscrizione, distanze e dislivelli non sono ancora verificati.',
    noResults: 'Nessuna gara corrisponde ai filtri. Prova un’altra data, un altro paese o stato di verifica.', previous: 'Precedente', next: 'Successiva', pageOf: (p, n) => `Pagina ${p} di ${n}`,
    notesTitle: 'Note su fonti e verifica.',
    notes: (m, y, ended) => `${y === ARCHIVE_SEASON ? `La stagione 2026 è conclusa. L’archivio è l’istantanea delle fonti del ${m.asOf}; le correzioni pubblicate dopo potrebbero mancare.` : ended ? `La stagione ${y} è conclusa. Le sue gare restano elencate con le date pubblicate dalle fonti ufficiali.` : `Le gare ${y} provengono dal calendario UCI juniores ufficiale e da date verificate ogni giorno nelle fonti ufficiali. Altre gare compaiono quando gli organizzatori pubblicano le date.`} Le date sono quelle dell’archivio delle fonti, non esiti confermati; ${m.missingDates} record non hanno una data esatta. La partecipazione U19 non è verificata per ogni gara. Le gare annullate restano elencate e indicate. ${m.mergedRecords} record uniti e ${m.semanticDuplicateRecords} duplicati sono nascosti per evitare doppi conteggi. Le posizioni sulla mappa sono centri approssimativi di località, aree o paesi, non coordinate di partenza. I livelli 2026 seguono la classificazione Young Peloton, i livelli UCI delle stagioni successive il calendario UCI ufficiale; gli altri non sono verificati.`,
    pagesLabel: 'Pagine',
  },
  de: {
    metaTitle: 'Young Peloton — Europäischer U19-Rennkalender {season}',
    metaDescription: 'Europäische Junioren-Straßenrennen (U19) {season}: Termine, offizielle Quellen, Kennzeichnung der U19- und Terminbestätigung und eine interaktive Karte. Mit Archiv vergangener Saisons.',
    ogTitle: 'Young Peloton — Europäischer U19-Rennkalender',
    heroA: 'Finde dein nächstes', heroB: 'U19-Radrennen', heroText: 'Suche europäische Junioren-Radrennen nach Land, Datum und Rennart. Vergleiche geprüfte Informationen und plane deine Saison an einem Ort.',
    heroNote: 'Die Renninformationen stammen aus Veranstaltungslisten. Bestätige Anmeldedetails immer beim Veranstalter.',
    nextRace: 'Nächstes Rennen',
    profileHelp: 'Je höher der Anstieg, desto mehr Rennen in dieser Woche. Fahre die Saison ab und wähle eine Woche oder einen Monat.',
    profileTotal: (races, countries) => `${races} in ${countries} Ländern und Regionen.`,
    couldNotLoad: 'Rennen konnten nicht geladen werden.', retry: 'Erneut versuchen', loadingSeason: 'Saison wird geladen…', loadingParts: (d, t) => `Rennen werden geladen ${d} von ${t}…`,
    season: 'Saison', archive: 'Archiv {season}', current: 'Saison {season}', known: 'Bekannte europäische Rennen mit offiziell veröffentlichten Terminen für {season}.',
    backToRace: '← Zurück zu den Renndetails', showingLinked: 'Verlinktes Rennen:', linkMissing: 'Dieses Rennen ist nicht im aktuellen Archiv.', showAll: 'Alle Rennen anzeigen',
    headingList: 'Rennen finden', headingMonth: 'Monatskalender', headingMap: 'Rennen in ganz Europa',
    mapLinked: 'Ort des ausgewählten Rennens.', mapAll: 'Alle unterschiedlichen Rennen der Saison, einschließlich gekennzeichneter Absagen. Listenfilter gelten nicht für die Karte.',
    exportIcs: 'Kalender exportieren (.ics)',
    advancedShow: 'Erweiterte Filter', advancedHide: 'Erweiterte Filter ausblenden',
    search: 'Name oder Ort suchen', searchPlaceholder: 'Rennen, Ort, Region…', countries: 'Länder', months: 'Monate', categories: 'Kategorien',
    entryMethod: 'Anmeldung', raceLevel: 'Rennniveau', verification: 'U19-Prüfung', raceState: 'Rennstatus', from: 'Von', until: 'Bis', raceTypes: 'Rennarten',
    men: 'Männer', women: 'Frauen', active: 'Aktiv', cancelled: 'Abgesagt', merged: 'Zusammengeführt / archiviert',
    statuses: { confirmed: 'U19 bestätigt', conditional: 'U19 bedingt', review: 'Prüfung nötig', no: 'U19 nicht bestätigt' },
    types: { road: 'Straßenrennen', 'time trial': 'Zeitfahren', stage: 'Etappenrennen', criterium: 'Kriterium', 'hill climb': 'Bergzeitfahren' },
    levels: { uci: 'UCI / international', national: 'National', regional: 'Regional', unverified: 'Niveau nicht geprüft' },
    entries: { individual: 'Einzelanmeldung', team: 'Vereins- / Teamanmeldung', invitation: 'Nur auf Einladung', unknown: 'Anmeldung nicht bestätigt' },
    upcomingOnly: 'Nur kommende', savedRaces: n => `Gespeicherte Rennen (${n})`, showArchived: n => `Archivierte zusammengeführte / doppelte Datensätze anzeigen (${n})`, reset: 'Filter zurücksetzen',
    showing: (a, b, t) => `${a}–${b} von ${t} Rennen`, perPage: 'Rennen pro Seite',
    note: 'Die Termine {season} stammen aus offiziellen Quellen. Tägliche Prüfungen suchen bestätigte Termine bekannter Rennen; Vorjahrestermine werden nie übernommen. Termine können sich ändern. Jedes Rennen erscheint einmal. Meldeschluss, Distanzen und Höhenmeter sind noch nicht geprüft.',
    noResults: 'Keine Rennen entsprechen diesen Filtern. Versuche ein anderes Datum, Land oder einen anderen Prüfstatus.', previous: 'Zurück', next: 'Weiter', pageOf: (p, n) => `Seite ${p} von ${n}`,
    notesTitle: 'Hinweise zu Quellen und Prüfung.',
    notes: (m, y, ended) => `${y === ARCHIVE_SEASON ? `Die Saison 2026 ist beendet. Das Archiv ist der Quellenstand vom ${m.asOf}; später veröffentlichte Korrekturen können fehlen.` : ended ? `Die Saison ${y} ist beendet. Ihre Rennen bleiben mit den Terminen gelistet, die offizielle Quellen veröffentlicht haben.` : `Rennen ${y} stammen aus dem offiziellen UCI-Juniorenkalender und aus Terminen, die täglich in offiziellen Quellen geprüft werden. Weitere Rennen erscheinen, sobald Veranstalter ihre Termine veröffentlichen.`} Termine entsprechen dem Quellarchiv, nicht bestätigten Austragungen; ${m.missingDates} Einträge haben kein genaues Datum. Die U19-Teilnahme ist nicht bei jedem Rennen geprüft. Abgesagte Rennen bleiben gelistet und gekennzeichnet. ${m.mergedRecords} zusammengeführte und ${m.semanticDuplicateRecords} doppelte Datensätze sind standardmäßig ausgeblendet. Kartenpositionen sind ungefähre Orts-, Gebiets- oder Landesmittelpunkte, keine Startkoordinaten. Niveaus 2026 folgen der Young-Peloton-Klassifizierung, UCI-Niveaus späterer Saisons dem offiziellen UCI-Kalender; andere sind ungeprüft.`,
    pagesLabel: 'Seiten',
  },
  fr: {
    metaTitle: 'Young Peloton — Calendrier européen des courses U19 {season}',
    metaDescription: 'Courses cyclistes juniors (U19) sur route en Europe en {season} : dates, sources officielles, statut de confirmation U19 et des dates, et carte interactive. Archives des saisons passées incluses.',
    ogTitle: 'Young Peloton — Calendrier européen des courses U19',
    heroA: 'Trouve ta prochaine', heroB: 'course cycliste U19', heroText: 'Recherche les courses cyclistes juniors en Europe par pays, date et type de course. Compare des informations vérifiées et planifie ta saison au même endroit.',
    heroNote: 'Les informations proviennent des calendriers des épreuves. Vérifie toujours les inscriptions auprès de l’organisateur.',
    nextRace: 'Prochaine course',
    profileHelp: 'Plus la montée est haute, plus il y a de courses cette semaine-là. Parcours la saison et choisis une semaine ou un mois.',
    profileTotal: (races, countries) => `${races} dans ${countries} pays et régions.`,
    couldNotLoad: 'Impossible de charger les courses.', retry: 'Réessayer', loadingSeason: 'Chargement de la saison…', loadingParts: (d, t) => `Chargement des courses ${d} sur ${t}…`,
    season: 'Saison', archive: 'Archives {season}', current: 'Saison {season}', known: 'Courses européennes connues avec des dates {season} officiellement publiées.',
    backToRace: '← Retour aux détails de la course', showingLinked: 'Course liée :', linkMissing: 'Cette course n’est pas dans les archives actuelles.', showAll: 'Afficher toutes les courses',
    headingList: 'Trouver une course', headingMonth: 'Calendrier mensuel', headingMap: 'Courses à travers l’Europe',
    mapLinked: 'Emplacement de la course sélectionnée.', mapAll: 'Toutes les courses distinctes de la saison, y compris les annulations signalées. Les filtres de la liste ne s’appliquent pas à la carte.',
    exportIcs: 'Exporter le calendrier (.ics)',
    advancedShow: 'Filtres avancés', advancedHide: 'Masquer les filtres avancés',
    search: 'Nom ou lieu', searchPlaceholder: 'Course, ville, région…', countries: 'Pays', months: 'Mois', categories: 'Catégories',
    entryMethod: 'Mode d’inscription', raceLevel: 'Niveau', verification: 'Vérification U19', raceState: 'Statut', from: 'Du', until: 'Au', raceTypes: 'Types de course',
    men: 'Hommes', women: 'Femmes', active: 'Active', cancelled: 'Annulée', merged: 'Fusionnée / archivée',
    statuses: { confirmed: 'U19 confirmé', conditional: 'U19 conditionnel', review: 'À vérifier', no: 'U19 non confirmé' },
    types: { road: 'Course en ligne', 'time trial': 'Contre-la-montre', stage: 'Course par étapes', criterium: 'Critérium', 'hill climb': 'Course de côte' },
    levels: { uci: 'UCI / international', national: 'National', regional: 'Régional', unverified: 'Niveau non vérifié' },
    entries: { individual: 'Inscription individuelle', team: 'Inscription club / équipe', invitation: 'Sur invitation', unknown: 'Inscription non confirmée' },
    upcomingOnly: 'À venir uniquement', savedRaces: n => `Courses enregistrées (${n})`, showArchived: n => `Afficher les fiches archivées fusionnées / en double (${n})`, reset: 'Réinitialiser',
    showing: (a, b, t) => `Courses ${a}–${b} sur ${t}`, perPage: 'Courses par page',
    note: 'Les dates {season} proviennent de sources officielles. Des contrôles quotidiens recherchent les dates {season} confirmées ; les dates de l’année précédente ne sont jamais reprises. Les dates peuvent changer. Chaque épreuve apparaît une fois. Clôtures d’inscription, distances et dénivelés ne sont pas encore vérifiés.',
    noResults: 'Aucune course ne correspond à ces filtres. Essaie une autre date, un autre pays ou statut de vérification.', previous: 'Précédente', next: 'Suivante', pageOf: (p, n) => `Page ${p} sur ${n}`,
    notesTitle: 'Notes sur les sources et la vérification.',
    notes: (m, y, ended) => `${y === ARCHIVE_SEASON ? `La saison 2026 est terminée. Les archives sont l’instantané des sources du ${m.asOf} ; des corrections publiées ensuite peuvent manquer.` : ended ? `La saison ${y} est terminée. Ses courses restent listées avec les dates publiées par leurs sources officielles.` : `Les courses ${y} proviennent du calendrier UCI juniors officiel et de dates vérifiées chaque jour dans les sources officielles. D’autres courses apparaissent dès que les organisateurs publient leurs dates.`} Les dates sont celles des archives sources, pas des résultats confirmés ; ${m.missingDates} fiches n’ont pas de date exacte. La participation U19 n’est pas vérifiée pour chaque course. Les courses annulées restent listées et signalées. ${m.mergedRecords} fiches fusionnées et ${m.semanticDuplicateRecords} doublons sont masqués par défaut. Les positions sur la carte sont des centres approximatifs de localités, zones ou pays, pas des coordonnées de départ. Les niveaux 2026 suivent la classification Young Peloton, les niveaux UCI des saisons suivantes le calendrier UCI officiel ; les autres ne sont pas vérifiés.`,
    pagesLabel: 'Pages',
  },
};

export const Route = createFileRoute('/')({
  // The opening season is rendered on the server (crawlers, slow phones and first paint see
  // the real calendar). If the live source feed is slow, the bundled UCI calendar is used and
  // the browser completes it.
  loader: async (): Promise<SeasonData & { complete: boolean; today: string }> => {
    const opening = openingSeason(), today = todayISO();
    if (cached?.opening === opening && Date.now() - cached.at < CACHE_MS) return { ...cached.data, complete: true, today };
    let season = opening;
    try {
      let data = await loadU19Races(undefined, AbortSignal.timeout(9000), season);
      // A new season nobody has published yet never replaces the calendar with an empty page.
      if (!data.races.length && season > FIRST_SEASON) data = await loadU19Races(undefined, AbortSignal.timeout(9000), --season);
      const result = { season, races: data.races, manifest: data.manifest };
      // Without the live feed only the bundled UCI races come back: let the browser retry then.
      const complete = data.races.length > bundledSeason(season).races.length;
      if (complete) cached = { at: Date.now(), opening, data: result };
      return { ...result, complete, today };
    } catch {
      return { season, ...bundledSeason(season), complete: false, today };
    }
  },
  head: ({ match, loaderData }) => {
    const lang = langFromSearch(match.search);
    const t = COPY[lang];
    const season = loaderData?.season ?? openingSeason();
    const description = forSeason(t.metaDescription, season);
    const url = SITE_URL + '/' + (lang === 'en' ? '' : `?lang=${lang}`);
    return {
      meta: [
        { title: forSeason(t.metaTitle, season) },
        { name: 'description', content: description },
        { property: 'og:title', content: t.ogTitle },
        { property: 'og:description', content: description },
        { property: 'og:type', content: 'website' },
        { property: 'og:url', content: url },
        { name: 'robots', content: 'index,follow,max-image-preview:large' },
      ],
      links: langLinks('/', lang),
    };
  },
  component: Index,
});

// The live feed changes at most a few times a day; keep it briefly (per server instance / tab).
const CACHE_MS = 10 * 60 * 1000;
type SeasonData = { season: number; races: U19Race[]; manifest: RaceManifest };
let cached: { at: number; opening: number; data: SeasonData } | undefined;

/* ------------------------------------------------------------------ */
/* Filter options and helpers                                          */
/* ------------------------------------------------------------------ */

const PAGE_SIZE = 24;
const PAGE_SIZES = [12, 24, 48, 96];
const MONTH_VALUES = Array.from({ length: 12 }, (_, i) => String(i + 1));
const CATEGORY_VALUES = ['men', 'women'] as const;
const STATUS_VALUES = ['confirmed', 'conditional', 'review', 'no'] as const;
const STATE_VALUES = ['active', 'cancelled', 'merged'] as const;
const TYPE_VALUES = ['road', 'time trial', 'stage', 'criterium', 'hill climb'] as const;
const DEFAULT_STATUSES = ['confirmed'];
const DEFAULT_STATES = ['active'];

const todayISO = () => new Date().toISOString().slice(0, 10);
const raceOverlaps = (r: U19Race, start: string, end: string) =>
  (!start || (r.enddate || r.date) >= start) && (!end || (r.date || r.enddate) <= end);
const raceTypeLabel = (r: U19Race) => englishRaceType(r.type).toLowerCase();

function downloadCsv(races: U19Race[], lang: Lang) {
  const t = (en: string) => tr(en, lang);
  const cols: [string, (r: U19Race) => string][] = [
    ['Race ID', r => r.id], ['Race', r => displayRaceName(r.name)], ['Country', r => countryLabel(r.countryCode, r.country, lang)], ['Location', r => racePlace(r.place, lang)],
    ['Date', r => r.date], ['End date', r => r.enddate], ['Category', r => raceCategory(r.sex, lang)], ['Type', r => raceType(r.type, lang)],
    ['U19 status', r => raceConfirmation(r.confirmation, lang)], ['U19 label', r => t(ELIGIBILITY_LABEL[eligibilityStatus(r)])], ['Field', r => isOpenRace(r) ? t(OPEN_LABEL) : isYouthRace(r) ? t(YOUTH_LABEL) : ''], ['Date label', r => t(DATE_LABEL[dateStatus(r)])],
    ['Race level', r => raceLevelText(getRaceLevel(r), lang).label], ['Race sublevel', r => raceLevelText(getRaceLevel(r), lang).subtype],
    ['Level evidence type', r => raceLevelText(getRaceLevel(r), lang).method], ['Level basis', r => raceLevelText(getRaceLevel(r), lang).basis], ['Race state', r => t(r.state === 'cancelled' ? 'Cancelled' : r.state === 'merged' ? 'Merged / archived' : 'Active')], ['Notice', r => raceNote(r.status, lang)],
    ['Entry method', r => entryLabel(r, t)], ['Entry evidence', r => getRaceEntry(r)?.sourceUrl || ''], ['Source', r => r.sourceUrl], ['U19 evidence', r => r.proofUrl || r.sourceUrl],
  ];
  const safeCell = (value: string) => {
    let s = value || '';
    // Avoid CSV formula execution in spreadsheet applications.
    if (/^[=+@\-\t\r]/.test(s)) s = "'" + s;
    return '"' + s.replace(/"/g, '""') + '"';
  };
  const lines = [cols.map(c => safeCell(t(c[0]))).join(','), ...races.map(r => cols.map(c => safeCell(c[1](r))).join(','))];
  const url = URL.createObjectURL(new Blob(['﻿' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a'); a.href = url; a.download = 'young-peloton-u19.csv'; document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 3000);
}

/* ------------------------------------------------------------------ */
/* Calendar filters: client-side React state, mirrored in the URL      */
/* ------------------------------------------------------------------ */

type Filters = {
  year: number; view: CalendarView; query: string;
  countries: string[]; months: string[]; categories: string[]; statuses: string[]; states: string[];
  types: string[]; levels: RaceLevel[]; entry: string[];
  from: string; to: string; upcoming: boolean; savedOnly: boolean; archived: boolean;
  page: number; pageSize: number; linkedRace: string;
};

const defaultFilters = (year: number): Filters => ({
  year, view: 'calendar', query: '',
  countries: [], months: [], categories: [], statuses: DEFAULT_STATUSES, states: DEFAULT_STATES,
  types: [], levels: [], entry: [],
  from: '', to: '', upcoming: false, savedOnly: false, archived: false,
  page: 1, pageSize: PAGE_SIZE, linkedRace: '',
});

/** Multi-value keys: [URL key, filter field, allowed values (null = any), default]. */
const LIST_PARAMS: [string, 'countries' | 'months' | 'categories' | 'statuses' | 'states' | 'types' | 'levels' | 'entry', readonly string[] | null, string[]][] = [
  ['country', 'countries', null, []],
  ['month', 'months', MONTH_VALUES, []],
  ['category', 'categories', CATEGORY_VALUES, []],
  ['verification', 'statuses', STATUS_VALUES, DEFAULT_STATUSES],
  ['state', 'states', STATE_VALUES, DEFAULT_STATES],
  ['type', 'types', TYPE_VALUES, []],
  ['level', 'levels', LEVEL_OPTIONS.map(x => x.value), []],
  ['entry', 'entry', ENTRY_OPTIONS.map(x => x.value), []],
];
const MANAGED_KEYS = ['year', 'from', 'to', 'q', 'view', 'upcoming', 'saved', 'archived', 'page', 'size', 'race', ...LIST_PARAMS.map(p => p[0])];

/** The opening season is the default and stays out of the URL; every other one is named. */
function filtersFromUrl(search: string, opening: number): Filters {
  const p = new URLSearchParams(search);
  const list = (key: string, allowed: readonly string[] | null, fallback: string[]) => {
    const all = p.getAll(key).flatMap(v => v.split(',')).filter(Boolean);
    if (all.includes('all')) return [];
    if (!all.length) return fallback;
    return [...new Set(allowed ? all.filter(x => allowed.includes(x)) : all)];
  };
  const f: Filters = defaultFilters(opening);
  for (const [key, field, allowed, fallback] of LIST_PARAMS) (f[field] as string[]) = list(key, allowed, fallback);
  if (seasons().includes(Number(p.get('year')))) f.year = Number(p.get('year'));
  f.view = p.get('view') === 'map' ? 'map' : p.get('view') === 'month' ? 'month' : 'calendar';
  f.query = p.get('q') || '';
  f.from = p.get('from') || '';
  f.to = p.get('to') || '';
  f.upcoming = p.get('upcoming') === '1';
  f.savedOnly = p.get('saved') === '1';
  f.archived = p.get('archived') === '1';
  f.page = Math.max(1, Number(p.get('page')) || 1);
  f.pageSize = PAGE_SIZES.includes(Number(p.get('size'))) ? Number(p.get('size')) : PAGE_SIZE;
  f.linkedRace = p.get('race') || '';
  return f;
}

function writeFiltersToUrl(f: Filters, opening: number): string {
  const url = new URL(window.location.href);
  for (const key of MANAGED_KEYS) url.searchParams.delete(key);
  if (f.year !== opening) url.searchParams.set('year', String(f.year));
  for (const [key, field, , fallback] of LIST_PARAMS) {
    const items = f[field] as string[];
    if (items.join(',') === fallback.join(',')) continue;
    if (items.length === 0 && fallback.length) url.searchParams.set(key, 'all');
    else items.forEach(item => url.searchParams.append(key, item));
  }
  const scalar: [string, string][] = [
    ['from', f.from], ['to', f.to], ['q', f.query],
    ['view', f.view === 'calendar' ? '' : f.view],
    ['upcoming', f.upcoming ? '1' : ''], ['saved', f.savedOnly ? '1' : ''], ['archived', f.archived ? '1' : ''],
    ['page', f.page > 1 ? String(f.page) : ''], ['size', f.pageSize !== PAGE_SIZE ? String(f.pageSize) : ''],
    ['race', f.linkedRace],
  ];
  for (const [k, v] of scalar) if (v) url.searchParams.set(k, v);
  if (!f.linkedRace) url.searchParams.delete('mapReturnTo');
  if (url.toString() !== window.location.href) window.history.replaceState(window.history.state, '', url.toString());
  return url.pathname + url.search;
}

function useCalendarFilters(openingNow: number) {
  const [opening] = useState(openingNow);
  const [filters, setFilters] = useState<Filters>(() => defaultFilters(opening));
  const [ready, setReady] = useState(false);
  const [mapCalendarReturn, setMapCalendarReturn] = useState('/');
  const [calendarReturnTo, setCalendarReturnTo] = useState('/');

  useEffect(() => {
    setFilters(filtersFromUrl(window.location.search, opening));
    setMapCalendarReturn(safeCalendarReturn(new URLSearchParams(window.location.search).get('mapReturnTo')) || '/');
    setReady(true);
  }, [opening]);

  useEffect(() => {
    if (ready) setCalendarReturnTo(writeFiltersToUrl(filters, opening));
  }, [filters, ready, opening]);

  /** Update fields; any filter change returns to page 1 and leaves a linked single race. */
  const update = useCallback((patch: Partial<Filters>) => setFilters(f => ({ ...f, linkedRace: '', page: 1, ...patch })), []);
  const setPage = useCallback((page: number) => setFilters(f => ({ ...f, page })), []);
  const reset = useCallback(() => setFilters(f => ({ ...defaultFilters(f.year), view: f.view, pageSize: f.pageSize })), []);

  return { filters, ready, update, setPage, reset, mapCalendarReturn, calendarReturnTo };
}

function applyFilters(races: U19Race[], f: Filters, saved: string[], lang: Lang) {
  const q = f.query.trim().toLocaleLowerCase();
  const today = todayISO();
  return races.filter(r => {
    if (seasonOf(r) !== f.year) return false;
    if (f.linkedRace) return r.id === f.linkedRace;
    if (!f.archived && !visibleRace(r)) return false;
    if (f.savedOnly && !saved.includes(r.id)) return false;
    if (f.upcoming && (r.enddate || r.date) < today) return false;
    if (f.countries.length && !f.countries.includes(r.countryCode)) return false;
    if (f.months.length && !f.months.some(m => raceOverlaps(r, `${f.year}-${m.padStart(2, '0')}-01`, new Date(Date.UTC(f.year, Number(m), 0)).toISOString().slice(0, 10)))) return false;
    if (f.categories.length && !f.categories.some(c => categoryIncludes(r.sex, c === 'men' ? 'men' : 'women'))) return false;
    if (f.statuses.length && !f.statuses.includes(r.bucket)) return false;
    if (f.states.length && !f.states.includes(r.state)) return false;
    if (f.types.length && !f.types.some(t => raceTypeLabel(r).includes(t))) return false;
    if (f.levels.length && !f.levels.includes(getRaceLevel(r).level)) return false;
    if (!matchesEntry(r, f.entry)) return false;
    if ((f.from || f.to) && !raceOverlaps(r, f.from, f.to)) return false;
    if (q && !`${r.name} ${displayRaceName(r.name)} ${r.place} ${r.region} ${r.country} ${countryLabel(r.countryCode, r.country)} ${countryLabel(r.countryCode, r.country, lang)} ${englishCategory(r.sex)} ${englishRaceType(r.type)} ${englishConfirmation(r.confirmation)} ${englishRaceNote(r.status)} ${raceCategory(r.sex, lang)} ${raceType(r.type, lang)}`.toLocaleLowerCase().includes(q)) return false;
    return true;
  });
}

/* ------------------------------------------------------------------ */
/* Page                                                                */
/* ------------------------------------------------------------------ */

function Index() {
  const { lang, locale } = useLang();
  const t = COPY[lang];
  const { saved, toggle: toggleSaved, error: saveError } = useRacingSeason();
  const initial = Route.useLoaderData();
  const { filters: f, ready, update, setPage, reset, mapCalendarReturn, calendarReturnTo } = useCalendarFilters(initial.season);
  const [races, setRaces] = useState<U19Race[]>(initial.races);
  const [manifest, setManifest] = useState<RaceManifest | null>(initial.manifest);
  const ended = seasonEnded(f.year);
  const [progress, setProgress] = useState<[number, number] | null>(null);
  const [loadError, setLoadError] = useState('');
  const [advanced, setAdvanced] = useState(false);
  const tab = f.view;

  const jump = (view: CalendarView) => {
    update({ view, page: f.page });
    requestAnimationFrame(() => document.getElementById('race-results')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  };

  useEffect(() => {
    if (!ready) return;
    setLoadError(''); setProgress(null);
    if (f.year === initial.season) {
      // Already rendered from the route loader; only complete it if the server used the bundled fallback.
      setRaces(initial.races); setManifest(initial.manifest);
      if (initial.complete) return;
    } else {
      setManifest(null); setRaces([]);
    }
    const controller = new AbortController();
    loadU19Races((done, total) => setProgress([done, total]), controller.signal, f.year)
      .then(({ races, manifest }) => { if (controller.signal.aborted) return; setRaces(races); setManifest(manifest); })
      .catch(err => { if (!controller.signal.aborted && f.year !== initial.season) setLoadError(String(err?.message || err)); });
    return () => controller.abort();
  }, [f.year, ready, initial]);

  useEffect(() => { if (ready) document.title = forSeason(t.metaTitle, f.year); }, [f.year, ready, t]);
  useEffect(() => {
    if (!manifest) return;
    try {
      const pos = sessionStorage.getItem('yp-calendar-scroll');
      if (pos) { sessionStorage.removeItem('yp-calendar-scroll'); requestAnimationFrame(() => window.scrollTo(0, Number(pos) || 0)); }
    } catch { /* storage disabled */ }
  }, [manifest]);

  const countries = useMemo(
    () => [...new Map(races.map(r => [r.countryCode, countryLabel(r.countryCode, r.country, lang)])).entries()].sort((a, b) => a[1].localeCompare(b[1], locale)),
    [races, lang, locale],
  );
  const monthNames = useMemo(() => MONTH_VALUES.map(m => new Intl.DateTimeFormat(locale, { month: 'long', timeZone: 'UTC' }).format(new Date(Date.UTC(2026, Number(m) - 1, 15)))), [locale]);
  const selectedLinkedRace = races.find(r => r.id === f.linkedRace);
  const filtered = useMemo(() => applyFilters(races, f, saved, lang), [races, f, saved, lang]);
  // The map shows the whole season, independent of hidden list filters.
  const mapRaces = useMemo(() => races.filter(r => (f.linkedRace ? r.id === f.linkedRace : visibleRace(r))), [races, f.linkedRace]);
  const displayedRaces = tab === 'map' ? mapRaces : filtered;
  const pages = Math.max(1, Math.ceil(filtered.length / f.pageSize));
  const currentPage = Math.min(f.page, pages);
  const shown = filtered.slice((currentPage - 1) * f.pageSize, currentPage * f.pageSize);
  // The profile shows the whole season as the list opens it, so a week holds the same races in both.
  const seasonRaces = useMemo(() => applyFilters(races, defaultFilters(f.year), [], lang), [races, f.year, lang]);
  const seasonCountries = useMemo(() => new Set(seasonRaces.map(r => r.countryCode)).size, [seasonRaces]);
  // The server's day first, so that the page does not jump; it may be another day where the reader is.
  const [today, setToday] = useState(initial.today);
  useEffect(() => setToday(todayISO()), []);
  const nextRace = seasonRaces.find(r => r.date >= today);
  const showOnly = (patch: Partial<Filters>) => {
    update({ ...defaultFilters(f.year), pageSize: f.pageSize, ...patch });
    requestAnimationFrame(() => document.getElementById('race-results')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  };
  const n = (x: number) => x.toLocaleString(locale);
  const count = (x: number) => raceCount(x, lang, locale);
  // On phones the filters open on request; the button says how many are set.
  const setFiltersCount = LIST_PARAMS.filter(([, field, , fallback]) => (f[field] as string[]).join() !== fallback.join()).length + (f.from ? 1 : 0) + (f.to ? 1 : 0);
  const more = advanced ? '' : 'max-sm:hidden';
  const raceSearch = langSearch(lang);
  const rememberScroll = () => { try { sessionStorage.setItem('yp-calendar-scroll', String(window.scrollY)); } catch { /* storage disabled */ } };

  return <main className="min-h-screen bg-background text-foreground">
    <SiteHeader active={tab} onView={jump}>
      <div className="yp-wrap yp-hero">
        <h1 className="yp-title">{t.heroA} {t.heroB}</h1>
        <div className="yp-hero-text space-y-3">
          <p>{t.heroText}</p>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
            <label className="sr-only" htmlFor="season">{t.season}</label>
            <select id="season" className="yp-season-select" value={f.year} onChange={e => update({ year: Number(e.target.value), from: '', to: '' })}>
              {seasons().map(year => <option key={year} value={year}>{forSeason(seasonEnded(year) ? t.archive : t.current, year)}</option>)}
            </select>
            <span role="status">{manifest ? t.profileTotal(count(seasonRaces.length), n(seasonCountries)) : loadError ? '' : progress ? t.loadingParts(progress[0], progress[1]) : t.loadingSeason}</span>
          </div>
          {nextRace && <p className="yp-next"><span>{t.nextRace}, {new Intl.RelativeTimeFormat(locale, { numeric: 'auto' }).format(Math.round((Date.parse(nextRace.date) - Date.parse(today)) / 86400000), 'day')}</span>
            <Link to="/race/$raceId" params={{ raceId: nextRace.id }} search={raceSearch}>{displayRaceName(nextRace.name)}</Link></p>}
        </div>
      </div>
      <SeasonProfile races={seasonRaces} year={f.year} next={nextRace} onWeek={(from, to) => showOnly({ from, to })} onMonth={month => showOnly({ months: [String(month)] })} />
    </SiteHeader>

    <div className="yp-wrap pb-6 pt-6">
      <p className="text-ink-soft">{t.profileHelp}</p>
      {loadError && <div role="alert" className="yp-note mt-6"><strong>{t.couldNotLoad}</strong> {loadError} <button className="ml-2 yp-link" onClick={() => window.location.reload()}>{t.retry}</button></div>}
      {manifest && <>
        {tab === 'map' && f.linkedRace && <a href={raceDetailUrl(f.linkedRace, mapCalendarReturn)} className="yp-button mt-8">{t.backToRace}</a>}
        {f.linkedRace && <div role="status" className="yp-note mt-6">{selectedLinkedRace ? <>{t.showingLinked} <strong>{displayRaceName(selectedLinkedRace.name)}</strong></> : t.linkMissing} <button type="button" className="ml-3 yp-link" onClick={reset}>{t.showAll}</button></div>}

        <div id="race-results" className="mb-5 mt-10 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
          <h2 className="yp-heading">{tab === 'calendar' ? t.headingList : tab === 'month' ? t.headingMonth : t.headingMap}</h2>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-2">
            <span className="mr-2 font-semibold tabular-nums max-sm:w-full" role="status">{count(displayedRaces.length)}</span>
            <button type="button" className="yp-button" onClick={() => downloadCsv(displayedRaces, lang)} disabled={displayedRaces.length === 0}><ArrowDownToLine size={17} aria-hidden="true" /> CSV</button>
            <button type="button" className="yp-button" onClick={() => downloadIcs(displayedRaces, lang)} disabled={displayedRaces.length === 0}><CalendarDays size={17} aria-hidden="true" /> {t.exportIcs}</button>
          </div>
          {tab === 'map' && <p className="w-full max-w-[72ch] text-ink-soft">{f.linkedRace ? t.mapLinked : t.mapAll}</p>}
        </div>

        {tab !== 'map' && <div className="mb-8">
          <div className="yp-filters">
            <div className="yp-filter yp-filter-wide" data-set={Boolean(f.query)}><label className="yp-filter-control"><span className="yp-filter-label">{t.search}</span><span className="yp-filter-value"><input type="search" value={f.query} onChange={e => update({ query: e.target.value })} placeholder={t.searchPlaceholder} /></span></label></div>
            <MultiRaceFilter className={more} label={t.countries} choices={countries.map(([value, label]) => ({ value, label }))} selected={f.countries} onChange={v => update({ countries: v })} searchable />
            <MultiRaceFilter className={more} label={t.months} choices={MONTH_VALUES.map((value, i) => ({ value, label: monthNames[i]! }))} selected={f.months} onChange={v => update({ months: v })} />
            <MultiRaceFilter className={more} label={t.categories} choices={[{ value: 'men', label: t.men }, { value: 'women', label: t.women }]} selected={f.categories} onChange={v => update({ categories: v })} />
            <MultiRaceFilter className={more} label={t.raceLevel} choices={LEVEL_OPTIONS.map(o => ({ value: o.value, label: t.levels[o.value] || o.label }))} selected={f.levels} onChange={v => update({ levels: v as RaceLevel[] })} />
            <MultiRaceFilter className={more} label={t.raceTypes} choices={TYPE_VALUES.map(value => ({ value, label: t.types[value] }))} selected={f.types} onChange={v => update({ types: v })} />
            <MultiRaceFilter className={more} label={t.entryMethod} choices={ENTRY_OPTIONS.map(o => ({ value: o.value, label: t.entries[o.value] || o.label }))} selected={f.entry} onChange={v => update({ entry: v })} />
            <MultiRaceFilter className={more} label={t.verification} choices={STATUS_VALUES.map(value => ({ value, label: t.statuses[value] }))} selected={f.statuses} onChange={v => update({ statuses: v })} />
            <MultiRaceFilter className={more} label={t.raceState} choices={[{ value: 'active', label: t.active }, { value: 'cancelled', label: t.cancelled }, ...(f.archived ? [{ value: 'merged', label: t.merged }] : [])]} selected={f.states} onChange={v => update({ states: v })} />
            {([['from', t.from], ['to', t.until]] as const).map(([key, label]) => <div key={key} className={`yp-filter ${more}`} data-set={Boolean(f[key])}>
              <label className="yp-filter-control"><span className="yp-filter-label">{label}</span><span className="yp-filter-value"><input type="date" value={f[key]} onChange={e => update({ [key]: e.target.value })} /></span></label></div>)}
          </div>
          <div className="yp-switches">
            <button type="button" className="yp-button sm:hidden" aria-expanded={advanced} onClick={() => setAdvanced(v => !v)}><ListFilter size={18} aria-hidden="true" />{advanced ? t.advancedHide : t.advancedShow}{setFiltersCount > 0 && ` (${setFiltersCount})`}</button>
            <label><input type="checkbox" checked={f.upcoming} onChange={e => update({ upcoming: e.target.checked })} />{t.upcomingOnly}</label>
            <label><input type="checkbox" checked={f.savedOnly} onChange={e => update({ savedOnly: e.target.checked })} />{t.savedRaces(saved.length)}</label>
            <label className={more}><input type="checkbox" checked={f.archived} onChange={e => update({ archived: e.target.checked, states: DEFAULT_STATES })} />{t.showArchived(manifest.mergedRecords + manifest.semanticDuplicateRecords)}</label>
            <button type="button" onClick={reset} className="inline-flex min-h-11 items-center gap-2 yp-link sm:ml-auto"><RotateCcw size={15} aria-hidden="true" /> {t.reset}</button>
          </div>
        </div>}

        {saveError && <p role="alert" className="mb-4 font-semibold text-flamme">{tr(saveError, lang)}</p>}
        {tab === 'map' ? <U19Map races={mapRaces} returnTo={calendarReturnTo} focusRaceId={f.linkedRace} />
          : tab === 'month' ? <RaceMonthCalendar races={filtered} year={f.year} saved={saved} onToggleSaved={toggleSaved} returnTo={calendarReturnTo} />
          : <>
            <div className="flex flex-wrap items-center justify-between gap-x-6">
              <RaceStatusLegend />
              <p className="text-ink-soft">{t.showing(filtered.length ? (currentPage - 1) * f.pageSize + 1 : 0, Math.min(currentPage * f.pageSize, filtered.length), n(filtered.length))}</p>
            </div>
            {filtered.length === 0 && <p className="yp-note mt-6 py-10 text-center">{t.noResults}</p>}
            <RaceItinerary races={shown} all={filtered} saved={saved} onToggle={r => void toggleSaved(r.id, seasonOf(r), r)} returnTo={calendarReturnTo} onOpen={rememberScroll} />
            <div className="mt-8 flex flex-wrap items-center justify-between gap-4">
              {pages > 1 ? <nav aria-label={t.pagesLabel} className="flex flex-wrap items-center gap-3">
                <button type="button" className="yp-button" disabled={currentPage <= 1} onClick={() => setPage(Math.max(1, currentPage - 1))}>{t.previous}</button>
                <span className="tabular-nums">{t.pageOf(currentPage, pages)}</span>
                <button type="button" className="yp-button" disabled={currentPage >= pages} onClick={() => setPage(Math.min(pages, currentPage + 1))}>{t.next}</button>
              </nav> : <span />}
              <label htmlFor="races-per-page" className="flex items-center gap-3 text-ink-soft">{t.perPage}
                <select id="races-per-page" value={f.pageSize} onChange={e => update({ pageSize: Number(e.target.value) })} className="yp-field !w-auto">
                  {PAGE_SIZES.map(size => <option key={size} value={size}>{size}</option>)}
                </select>
              </label>
            </div>
          </>}
        {tab !== 'map' && <CountryEntryGuide codes={f.countries} />}

        <aside className="mt-16 grid gap-x-12 gap-y-4 border-t-[3px] border-ink pt-5 text-[.9375rem] text-ink-soft lg:grid-cols-2">
          <div className="space-y-3">
            {!ended && <p className="font-semibold text-ink">{forSeason(t.known, f.year)}</p>}
            {!ended && <p>{forSeason(t.note, f.year)}</p>}
            <p>{t.heroNote}</p>
          </div>
          <p><strong className="text-ink">{t.notesTitle}</strong> {t.notes(manifest, f.year, ended)}</p>
        </aside>
      </>}
    </div>
    <SiteFooter year={f.year} />
  </main>;
}
