import { describe, expect, it } from 'vitest';
import { hasTranslation, raceNote, racePlace, savedChangeText, tr } from './translate';
import { displayPlace, displayRaceName } from './race-name';
import { DATE_HELP, DATE_LABEL, ELIGIBILITY_HELP, ELIGIBILITY_LABEL, OPEN_HELP, OPEN_LABEL, YOUTH_HELP, YOUTH_LABEL, dateStatus } from './race-status';
import { EXCEL_LEVEL_META } from './race-level-data';
import { COUNTRY_REQUIREMENTS } from './country-requirements';
import { browserLabels, getInstallGuidance, platformLabels, type InstallBrowser, type InstallPlatform } from './pwa-install';
import { REPORT_TYPES } from './issue-report';
import { ENTRY_OPTIONS, RACE_ENTRY } from './race-entry';
import { UCI_2027_RACES } from './uci-2027';
import { englishCategory, englishConfirmation, englishRaceNote, englishRaceType } from './u19-english';

const missing = (texts: Iterable<string>) => [...new Set(texts)].filter(text => text && !hasTranslation(text));

describe('interface translations', () => {
  it('translates and fills placeholders', () => {
    expect(tr('Show all {n} races', 'sl', { n: 12 })).toBe('Prikaži vseh 12 dirk');
    expect(tr('Show all {n} races', 'en', { n: 12 })).toBe('Show all 12 races');
    expect(tr('Untranslated official name', 'de')).toBe('Untranslated official name');
  });

  it('covers confirmation labels, race levels and entry options', () => {
    expect(missing([...Object.values(ELIGIBILITY_LABEL), ...Object.values(ELIGIBILITY_HELP), ...Object.values(DATE_LABEL), ...Object.values(DATE_HELP), OPEN_LABEL, OPEN_HELP, YOUTH_LABEL, YOUTH_HELP])).toEqual([]);
    expect(missing(Object.values(EXCEL_LEVEL_META).flatMap(m => [m.label, m.subtype, m.method, m.basis]).filter(x => !/^UCI \d/.test(x) || x.includes('Nations')))).toEqual([]);
    expect(missing([...ENTRY_OPTIONS.map(o => o.label), ...Object.values(RACE_ENTRY).map(e => e.details), ...REPORT_TYPES])).toEqual([]);
  });

  it('covers every country entry note and federation reply', () => {
    expect(missing(Object.values(COUNTRY_REQUIREMENTS).flatMap(c => [c.licence, c.note, c.federationEmail?.details ?? '']))).toEqual([]);
  });

  it('covers every installation step', () => {
    const texts: string[] = [...Object.values(browserLabels).filter(x => x === 'Other browser'), platformLabels.other];
    for (const browser of Object.keys(browserLabels) as InstallBrowser[])
      for (const platform of Object.keys(platformLabels) as InstallPlatform[]) {
        const guide = getInstallGuidance({ browser, platform });
        texts.push(...guide.steps, guide.note);
      }
    expect(missing(texts)).toEqual([]);
  });

  it('covers the bundled 2027 calendar labels', () => {
    expect(missing(UCI_2027_RACES.flatMap(r => [englishCategory(r.sex), englishRaceType(r.type), englishConfirmation(r.confirmation), englishRaceNote(r.status)]))).toEqual([]);
  });

  it('translates numbered source notes and saved-race change notes', () => {
    expect(raceNote('Objavljenih 8 uvrstitev UCI; popolnost protokola ni dokazana', 'fr')).toBe('8 classements UCI publiés ; exhaustivité des résultats non établie');
    expect(savedChangeText('Start date: 2027-04-01 → 2027-04-02', 'it')).toBe('Data di inizio: 2027-04-01 → 2027-04-02');
    expect(savedChangeText('2027 race date confirmed: 2027-05-01', 'sl')).toBe('Potrjen datum dirke 2027: 2027-05-01');
    expect(savedChangeText('2028 race date confirmed: 2028-05-01', 'sl')).toBe('Potrjen datum dirke 2028: 2028-05-01');
    expect(racePlace('', 'de')).toBe('Ort nicht angegeben');
  });

  it('translates the source notes the daily reader writes in later seasons', () => {
    expect(raceNote('2027 dates published in the official national federation calendar.', 'sl')).toBe('Datumi za 2027 so objavljeni v uradnem koledarju nacionalne zveze.');
    expect(raceNote('2028 dates published in the official national federation calendar.', 'sl')).toBe('Datumi za 2028 so objavljeni v uradnem koledarju nacionalne zveze.');
    // Calendars that are not a federation's own are named (scripts/source-sync/event_lists.py, published_in).
    expect(raceNote('2027 dates published in the road race calendar of The British Continental.', 'sl')).toBe('Datumi za 2027 so objavljeni v cestnem koledarju revije The British Continental.');
    expect(raceNote('New open race: juniors race together with riders of other categories, every licensed rider can enter; 2028 dates published in the road race calendar of The British Continental.', 'fr')).toContain('dates 2028 publiées dans le calendrier route du magazine The British Continental.');
    expect(raceNote('2027 dates published in the official calendar of the regional federation.', 'de')).toBe('Termine 2027 im offiziellen Kalender des Landesverbands veröffentlicht.');
    expect(raceNote('National championship: 2028 dates of the whole event published in the official calendar of the regional federation; the day of the junior race is not published yet.', 'sl')).toBe('Državno prvenstvo: datumi celotnega dogodka v 2028 so objavljeni v uradnem koledarju regionalne zveze; dan mladinske dirke še ni objavljen.');
    expect(raceNote('2027 dates published on the official website of the organiser.', 'de')).toBe('Termine 2027 auf der offiziellen Website des Veranstalters veröffentlicht.');
    // French races whose title names U19 women (scripts/source-sync/ffc_discovery.py, OPEN_STATUS).
    expect(raceNote('Open race for women: U19 women start together with U17 boys; 2028 dates published on the FFC calendar.', 'sl')).toBe('Odprta dirka za ženske: mladinke štartajo skupaj s kadeti (U17); datumi za 2028 so objavljeni v koledarju FFC.');
    expect(raceNote('Open race for women: U19 women start together with Access riders (FFC entry level); 2027 dates published on the FFC calendar.', 'fr')).toBe('Course ouverte aux femmes : les juniors femmes partent avec les coureurs Access (premier niveau FFC) ; dates 2027 publiées au calendrier FFC.');
    expect(raceNote('Verified from the 2028 UCI Men Junior calendar and competition details.', 'de')).toBe('Geprüft anhand des UCI-Kalenders 2028 Junioren und der Wettbewerbsdetails.');
    expect(raceNote('2028 is mentioned in a note nobody translated.', 'fr')).toBe('2028 is mentioned in a note nobody translated.');
  });
});

describe('race name display', () => {
  it('converts names published in capitals to a uniform style', () => {
    expect(displayRaceName('VOLTA CASTELLO')).toBe('Volta Castello');
    expect(displayRaceName('15° G.P.  F.W.R. BARON - VENETO - ITALIA')).toBe('15° G.P. F.W.R. Baron - Veneto - Italia');
    expect(displayRaceName("TOUR DE L'EURE U19")).toBe("Tour de l'Eure U19");
    expect(displayRaceName('VII GRAN PREMIO CICLISTA FEMENINO CIUDAD DE FUENLABRADA')).toBe('VII Gran Premio Ciclista Femenino Ciudad de Fuenlabrada');
    expect(displayRaceName('BOUCLES DE SEINE-ET-MARNE - SOUVENIR BERNARD MAILLET')).toBe('Boucles de Seine-et-Marne - Souvenir Bernard Maillet');
    expect(displayRaceName('Classic Région Sud U19 - HAUTES ALPES - LE DEVOLUY')).toBe('Classic Région Sud U19 - Hautes Alpes - Le Devoluy');
    expect(displayPlace('CASTELLON (CASTELLON)')).toBe('Castellon (Castellon)');
  });

  it('leaves normally written names alone', () => {
    for (const name of ['Kuurne - Brussel - Kuurne Juniors', 'E3 Saxo Classic', 'UCI Road World Championships 2027 — Men Junior', 'VeloBank Ślęża Tour Dolny Śląsk'])
      expect(displayRaceName(name)).toBe(name);
  });
});

describe('date confirmation label', () => {
  const base = { id: 'uci-2027-1', date: '2027-03-01', confirmation: 'U19 confirmed' };
  it('names where the date comes from', () => {
    expect(dateStatus(base)).toBe('uci');
    expect(dateStatus({ ...base, sourceUpdatedAt: '2026-11-01T00:00:00Z' })).toBe('official');
    expect(dateStatus({ ...base, id: 'SI-KZS-1' })).toBe('listed');
    expect(dateStatus({ ...base, id: 'SI-KZS-1', confirmation: 'Termin ni potrjen' })).toBe('unconfirmed');
    expect(dateStatus({ ...base, date: '' })).toBe('unconfirmed');
  });
});
