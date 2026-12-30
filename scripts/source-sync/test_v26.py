"""V26: French races that name U19 women, and the Estonian classes from the event page and the race guide."""
import pinned_season  # noqa: F401  (first: sets the season)
import datetime as dt
from pathlib import Path
import unittest
from unittest.mock import patch

import edition_links
import ffc_discovery as fd
import locations as loc
import national_calendars as nc
import test_v22
from core import Page
from test_ffc_discovery import BODIES, NOW, URLS
from test_national_calendars import race
from test_national_regions import EJL_PAGE
from test_v18 import StubFetcher
from test_v20 import published, run
from test_v22 import OPEN_NAME, ROW, open_page

SITE = Path(__file__).parents[2] / 'src/lib/dict/race-data.ts'


class FrenchWomen(unittest.TestCase):
    def test_a_title_that_names_u19_women(self):
        for code, name in (
                ('1.31.0', 'PRIX DE LA MUNICIPALITE - U17 + F U19 et +'), ('1.31', 'GRANDRIS U17 + FEMMES U 19 ET +'), ('1.31', 'COURS LA VILLE - U17 - FU19+'),
                ('1.31', 'Langeac U17 et Femmes 17 ans et +'), ('1.31', 'SCIONZIER U17 + féminines J-S'), ('1.31', 'ANNEMASSE U17 / FEMMES JS'),
                ('1.27', 'ACCESS + Femmes U19'), ('1.27.2', 'Prix du village - Access 1-2 / U19 F'), ('2.31', 'Tour U17 + Dames Juniors')):
            with self.subTest(name):
                sex, kind, status = fd.open_field(code, name)
                self.assertEqual((sex, kind), ('U19W', 'Stage race' if code.startswith('2.') else 'Road race'))
                self.assertIn('Access riders' if '27' in code else 'U17 boys', status)

    def test_a_title_that_does_not(self):
        for code, name in (
                ('1.31', 'GRAND PRIX U17'), ('1.31', 'PRIX DE LA VILLE U17 + F'), ('1.31', 'U17 + Femmes'), ('1.31', 'U17 F + U15'), ('1.31', 'U17 et U19'),
                ('1.27', 'PRIX DE LA VILLE - ACCESS H/F'), ('1.27', 'Access + Femmes'), ('1.27', 'Access sauf Femmes U19'), ('1.27', 'Access + U19'),
                # Classes for other riders only.
                ('1.33', 'U15 + F U19'), ('1.13', 'U23 + F U19')):
            with self.subTest(name):
                self.assertIsNone(fd.open_field(code, name))

    def test_women_only_class_with_other_spellings(self):
        for name in ('Bertignat Femmes U 19 et +', 'Pleyben - Femmes J-S', 'Femmes 17 ans et +'):
            self.assertEqual(fd.open_field('1.34', name)[0], 'U19W', name)
        self.assertIsNone(fd.open_field('1.34', 'Prix de la ville - Femmes'))

    def test_the_sex_of_an_open_race(self):
        for name, sex in (('BOURGUEIL OPEN 2-3 +U19 et F', 'M/Ž'), ('NAZELLES NEGRON - Open H et F', 'M/Ž'), ('VERNOU SUR BRENNE - OPEN 2-3-Femmes', 'M/Ž'),
                          ('VERNOU SUR BRENNE - OPEN 2-3', 'U19M'), ('PRIX OPEN 2-3 sauf femmes', 'U19M'), ('PRIX OPEN FEMMES', 'U19W')):
            self.assertEqual(fd.open_field('1.24', name)[0], sex, name)

    def test_the_event_page(self):
        def read(code, name):
            return fd.detail(Page(BODIES['brenne'].replace('1.14.0', code).replace('Classic Coeur de Brenne U19', name)), URLS['brenne'], NOW)
        found = read('1.31.0', 'Classic Coeur de Brenne U17 Hommes + F U19 et +')
        self.assertEqual((found['sex'], found['openRace'], found['date']), ('U19W', 1, '2027-03-06'))
        self.assertEqual(found['status'], 'Open race for women: U19 women start together with U17 boys; 2027 dates published on the FFC calendar.')
        self.assertIsNone(read('1.31.0', 'Classic Coeur de Brenne U17'))
        self.assertIsNone(read('1.35.0', 'Classic Coeur de Brenne Hommes'))  # a U19 women's class contradicted by the name

    def test_the_site_translates_every_status(self):
        site = SITE.read_text(encoding='utf-8')
        for status in fd.OPEN_STATUS.values():
            self.assertIn('"' + status.replace('"', '\\"') + '": [', site)


class WholeRun(unittest.TestCase):
    setUp, scan = test_v22.OpenRaceScan.setUp, test_v22.OpenRaceScan.scan
    NUMBER = 'FR-FFC-4436272001'

    def scan_as(self, name, code):
        page = next(iter(self.pages))
        self.pages[page] = self.pages[page].replace(self.listed, name)
        self.pages[URLS['brenne']] = open_page(name, code)
        self.listed = name
        return self.scan(due=True)[0]

    def last_season(self, name):
        self.listed = OPEN_NAME
        self.archive.append({**ROW, 'id': self.NUMBER, 'name': name, 'date': '2026-03-07', 'enddate': '2026-03-07', 'sourceUrl': URLS['brenne'], 'sex': 'Ž'})

    def test_last_seasons_results_do_not_question_the_event_page(self):
        # Results alone made last year's race "conditional"; the page of this season states the field itself.
        name = 'Classic Coeur de Brenne - U17 + F U19 et +'
        self.last_season(name)
        self.scan_as(name, '1.31.0')
        self.assertEqual((self.published[name]['sex'], self.published[name]['source2026Id'], self.review), ('U19W', self.NUMBER, []))
        # A page that does not is still a question.
        self.scan_as('Classic Coeur de Brenne - U17 + F', '1.31.0')
        self.assertTrue(self.review)

    def test_a_new_title_keeps_last_seasons_edition(self):
        self.last_season('Classic Coeur de Brenne - Chpt 36 - U17 + F U19 et +')
        name = 'Classic Coeur de Brenne - U17 + F U19 et +'
        status = self.scan_as(name, '1.31.0')
        self.assertEqual((self.published[name]['source2026Id'], status['linkedToEarlierEdition'], self.review), (self.NUMBER, 1, []))
        # A second run changes nothing.
        saved = self.published
        status = self.scan_as(name, '1.31.0')
        self.assertEqual((self.published, self.review, status['linkedToEarlierEdition']), (saved, [], 0))


class EditionLinks(unittest.TestCase):
    def link(self, name, old, date='2027-05-01', old_date='2026-05-02', sex='U19M', old_sex='M', number='FR-FFC-1', **extra):
        confirmed = {'new': {'id': 'new', 'name': name, 'date': date, 'sex': sex, 'officialEventId': number, 'source2026Id': '', **extra}}
        earlier = {'id': 'FR-FFC-1', 'name': old, 'date': old_date, 'sex': old_sex}
        linked = edition_links.link_editions(confirmed, [earlier, *confirmed.values()])
        self.assertEqual(bool(linked), confirmed['new']['source2026Id'] == 'FR-FFC-1' != extra.get('source2026Id'))
        return bool(linked)

    def test_the_wording_changes_the_number_stays(self):
        for name, old in (('PRIX DE VANDEINS Open1/ 2/3', 'PRIX DE VANDEINS Open 2/3'), ("80ème CIRCUIT DE L'ASCENSION", "79ème CIRCUIT DE L'ASCENSION"),
                          ('RUNGIS (94) - OPEN 3', 'MIN DE RUNGIS - OPEN 3 + ACCES 1'), ('MONTS - Open', 'MONTS - Open')):
            self.assertTrue(self.link(name, old), name)
        self.assertTrue(self.link('LOCHES - Access + F U19', 'LOCHES - Access + F U19 et +', sex='U19W', old_sex='M/Ž'))

    def test_what_is_not_the_same_race(self):
        old = 'PRIX DE VANDEINS Open 2/3'
        self.assertFalse(self.link('GRAND PRIX DE SAINT MARTIN BELLEVUE - Open 1/2/3', 'GRAND PRIX DE CHAVANOD - Open 1/2/3'))
        self.assertFalse(self.link(old, old, number='FR-FFC-2'))
        self.assertFalse(self.link(old, old, number='IT-FCI-1'))
        self.assertFalse(self.link(old, old, date='2027-09-01'))
        self.assertFalse(self.link(old, old, sex='U19W'))
        self.assertFalse(self.link(old, old, source2026Id='known'))

    def test_one_edition_is_continued_once(self):
        old = {'id': 'FR-FFC-1', 'name': 'PRIX DE VANDEINS', 'date': '2026-05-02', 'sex': 'M/Ž'}
        races = {key: {'id': key, 'name': 'PRIX DE VANDEINS', 'date': '2027-05-01', 'sex': sex, 'officialEventId': 'FR-FFC-1', 'source2026Id': link}
                 for key, sex, link in (('a', 'M/Ž', 'FR-FFC-1'), ('b', 'U19M', ''))}
        self.assertEqual(edition_links.link_editions(races, [old]), [])


class FrenchPlaces(unittest.TestCase):
    def test_a_word_of_the_title_is_not_the_town(self):
        # Hommes is a village near Tours.
        self.assertIsNone(loc.french_town('LA ROUCHOUZE - Open HOMMES ET FEMMES', 47.43, .3))
        self.assertEqual(loc.french_town('TOURS - EUROPE', 47.39, .69), 'Tours')
        self.assertEqual(loc.french_town('MONTS - Access + F U19 et +', 47.27, .64), 'Monts')
        self.assertIsNone(loc.french_town('LES 3 TOURS DU LAC', 46.0, 3.0))

    def test_a_town_read_from_such_a_word_is_corrected(self):
        stored = {'name': 'LA ROUCHOUZE - Open HOMMES ET FEMMES', 'place': 'Hommes', 'region': 'Indre-et-Loire', 'lat': 47.43, 'lon': .3, 'precision': 'town'}
        loc._follow_ffc(stored, 47.43, .3, 'Indre-et-Loire', 'town', 15)
        self.assertEqual(stored['place'], 'Indre-et-Loire')


def ejl_page(name, dates, place='Kuremaa', text='', guide=''):
    link = f'<p class="mb-0"><a href="{guide}" target="_blank">51. Tartu Noorte tuur juhend</a></p>' if guide else ''
    return (f'<small class="ms-1">            {dates}\n    </small></p>\n <h1 class="mb-5">{name}</h1>\n<div class="row"><h4 class="mb-1">{place}</h4>'
            f'<p class="mb-0">{dates}</p>{link}<article class="c-article"><p>{text}</p></article></div><footer>Juuniorid MJ NJ</footer>')


def ejl_list(*rows):
    return ''.join(f'<li><a class="c-competition-item" href="https://ejl.ee/voistlus/{rid}"><small>{date}</small><span class="badge js-listjs-discipline">MNT</span>'
                   f'<h5 class="mb-0 js-listjs-name">{name}</h5><small class="js-listjs-category">3. kategooria</small></a></li>' for rid, date, name in rows)


class Estonia(unittest.TestCase):
    GUIDE = 'https://portaal.ejl.ee/files/0d42dec1-bbef-43ac-8eef-d9cfcf2e030e.pdf'
    reader = nc.EJL()

    def entries(self, *rows):
        return self.reader.parse(ejl_list(*rows), self.reader.seeds()[0])[0]

    def fetched(self, entries, pages, guide=None):
        """The entries as the daily run completes them; `guide` is the text of the PDF, None a PDF that cannot be read."""
        fetcher = StubFetcher({url: body.encode() for url, body in pages.items()})
        with patch.object(nc, 'run_pdftotext', side_effect=(lambda *a: guide) if guide is not None else ValueError('unreadable')):
            self.cache = nc._fetch_classes(fetcher, self.reader, entries, {}, dt.date(2027, 5, 1))
        self.calls = [url for url, _ in fetcher.calls]
        return entries

    def test_days_place_and_classes_from_the_page(self):
        entry, = self.fetched(self.entries(('350', '25.06.2027', 'Juuru sõit')),
                              {'https://ejl.ee/voistlus/350': ejl_page('Juuru sõit', '25.06-27.06.2027', 'Juuru', 'Vanuseklassid: MJ, NJ, M/NU')})
        self.assertEqual((entry['date'], entry['enddate'], entry['place']), ('2027-06-25', '2027-06-27', 'Juuru'))
        self.assertEqual((entry['sexes'], entry['confirmedOnly'], entry['fields']), ({'U19M', 'U19W'}, set(), {'U19M': 'junior', 'U19W': 'junior'}))
        self.assertEqual({(r['sex'], r['date'], r['enddate']) for r in published(run(self.reader, [entry], []))},
                         {('U19M', '2027-06-25', '2027-06-27'), ('U19W', '2027-06-25', '2027-06-27')})

    def test_classes_from_the_race_guide(self):
        name = '52. Tartu noorte tuur'
        pages = {'https://ejl.ee/voistlus/361': ejl_page(name, '01.07-04.07.2027', guide=self.GUIDE), self.GUIDE: '%PDF'}
        entry, = self.fetched(self.entries(('361', '01.07.2027', name)), pages, 'Võistlus 01.07-04.07.2027, sündinud NJ või N16')
        self.assertEqual((entry['sexes'], entry['fields'], self.calls[-1]), ({'U19W'}, {'U19W': 'junior'}, self.GUIDE))
        self.assertEqual([r['sex'] for r in published(run(self.reader, [entry], []))], ['U19W'])
        # An unreadable guide or last season's: only a confirmed race is continued.
        for guide in (None, '', 'Võistlus 02.07-05.07.2026, sündinud NJ või N16'):
            entry, = self.fetched(self.entries(('361', '01.07.2027', name)), pages, guide)
            self.assertEqual((entry['confirmedOnly'], entry['enddate']), ({'U19M', 'U19W'}, '2027-07-04'))
            self.assertEqual(published(run(self.reader, [entry], [])), [])
            old = race('EE-EJL-260-Ž', '51. Rahvusvaheline Tartu noorte tuur', '2026-07-02', 'EE', 'Ž')
            self.assertEqual([r['sex'] for r in published(run(self.reader, [entry], [old]))], ['Ž'])

    def test_the_name_may_list_every_class(self):
        for name, sexes in (('Eesti meistrivõistlused (M/NJ, M/NU, M/NE)', {'U19M', 'U19W'}), ('Eesti meistrivõistlused (M/NU, M/NE, M/N19-80+)', set()),
                            ('Kriteerium (MJ, NE)', {'U19M'})):
            entry, = self.entries(('376', '25.06.2027', name))
            self.assertEqual((entry['sexes'], entry['confirmedOnly']), (sexes, set()), name)
            # Other classes on the page do not change it.
            detail = self.reader.parse_detail(ejl_page(name, '25.06.2027', text='MJ ja NJ sõidavad laupäeval'), entry)
            self.assertEqual((detail['sexes'], set(detail['fields'])), (sexes, sexes), name)

    def test_a_page_of_another_event_or_date_is_not_used(self):
        entry, = self.entries(('330', '01.05.2027', 'X Otepää GP'))
        for body in (ejl_page('IX Otepää GP', '01.05.2027'), ejl_page('X Otepää GP', '02.05.2027'), ejl_page('X Otepää GP', '01.05-01.06.2027'),
                     ejl_page('X Otepää GP', '31.02.2027'), '<html></html>'):
            self.assertIsNone(self.reader.parse_detail(body, entry))
        # The footer belongs to the site, not to the race.
        self.assertEqual(self.reader.parse_detail(ejl_page('X Otepää GP', '01.05.2027'), entry)['classes'], [])

    def test_a_cancelled_race(self):
        entry, = self.fetched(self.entries(('224', '02.05.2027', 'IX Otepää Rattaralli - võistlus jääb ära')), {})
        self.assertEqual((entry['name'], entry['cancelled'], self.calls), ('IX Otepää Rattaralli', True, []))
        old = race('EE-EJL-224-M', 'VIII Otepää Rattaralli', '2026-04-26', 'EE', 'M')
        self.assertEqual(published(run(self.reader, [entry], [old])), [])

    def test_the_sponsor_or_spelling_changes(self):
        for old, new in (('Unibet esitleb Kalevi Meistrivõistlused kriteeriumis', 'Kalevi MV kriteeriumisõidus'),
                         ('Unibet esitleb Tallinna meistrivõistlused kriteeriumis', 'Tallinna MV kriteeriumisõidus'),
                         ('EHL Profiles Eesti Meistrivõistlused Kriteeriumis / 68. Elva Tänavasõit', 'EHL Profiles 69. Elva Tänavasõit'),
                         ('Rein Pruuli 80. sünniaastapäeva ERI - 51. Rahvusvaheline Tartu noorte tuur', '52. Tartu Noortetuur'),
                         ('VIII Otepää Rattaralli', 'IX Otepää Ralli')):
            self.assertEqual(nc.estonian_key(old), nc.estonian_key(new), new)
        for a, b in (('Kalevi MV kriteeriumisõidus', 'Tallinna MV kriteeriumisõidus'), ('Eesti meistrivõistlused grupisõidus', 'Eesti meistrivõistlused eraldistardis'),
                     ('Otepää GP', 'Otepää Rattaralli'), ('Tartu Rattaralli', 'Tartu Noorte Tuur')):
            self.assertNotEqual(nc.estonian_key(a), nc.estonian_key(b), b)

    def test_the_list_of_the_season_still_parses(self):
        by_id = {e['eventId']: e for e in self.reader.parse(EJL_PAGE, self.reader.seeds()[0])[0]}
        self.assertEqual((by_id['376']['confirmedOnly'], by_id['330']['confirmedOnly']), (set(), {'U19M', 'U19W'}))


if __name__ == '__main__':
    unittest.main()
