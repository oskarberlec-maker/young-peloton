"""V22: French road races by licence level ("Open 2/3 - Access"), which U19 riders with an Open licence enter."""
import pinned_season  # noqa: F401  (first: sets the season)
import argparse
import contextlib
import io
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import ffc_discovery as fd
import run
import scheduling
from confirmations import CALENDAR, CALENDAR_WJ, dates_only, identity
from core import Page
from test_ffc_discovery import BODIES, NOW, PARENT, URLS
from uci_discovery import women_race_known

# As on every event page: the map with the town of the race.
MAP = '<div id="map"><div class="map-marker" lat="46,78912" lng="1,20345">Le 06/03/2027 - Route</div></div>'
U19_NAME = 'Classic Coeur de Brenne U19'
OPEN_NAME = 'Classic Coeur de Brenne - Open 2/3'
CARDS = [a for a in re.findall(r'<a\b.*?</a>', BODIES['march'], re.S) if 'brenne' in a or '/4877114003/' in a]
ROW = {'countryCode': 'FR', 'proofUrl': '', 'resultUrl': '', 'bucket': 'conditional', 'state': 'active', 'duplicate': 0}


def open_page(name=OPEN_NAME, code='1.25.0'):
    return BODIES['brenne'].replace('1.14.0', code).replace(U19_NAME, name) + MAP


class OpenClasses(unittest.TestCase):
    def test_classes_of_open_licences_only(self):
        for code in ('1.12.5', '1.12.6', '1.12.7', '1.24', '1.24.0', '1.24.1', '1.24.2', '1.25', '1.25.0', '1.25.1', '2.12.7', '2.25.1'):
            self.assertEqual(fd.open_field(code, 'Prix de la ville')[0], 'U19M', code)
        # Elite and Open 1 only, Access only, masters, U23, women without U19 in the title, professional.
        for code in ('1.12.1', '1.12.4', '1.27', '1.27.3', '1.33', '1.13', '1.34', '1.41.3', 'ME.1.2', '1.250'):
            self.assertIsNone(fd.open_field(code, 'Prix de la ville'), code)

    def test_the_name_says_whether_women_start_too(self):
        for name, sex in (('PLAINTEL - OPEN 3 + ACCESS 1-2-3-4 H/F', 'M/Ž'), ('MONTS - Open 1-2-3 + F U19 et +', 'M/Ž'),
                          ('GP de Wittenheim (Open3, Access1234, Dames)', 'M/Ž'), ('ST GILLES - TSB - Open 2-3-Access + Femmes', 'M/Ž'),
                          ('Prix de Sainte Colombe - Femmes (Elite - Open - Access)', 'U19W'), ('TEHEOBALD MANIA Dames', 'U19W'),
                          ('Yquelon - Elite - Open 1-2-3 - Trophée de la Manche sauf femme', 'U19M'),
                          ('VILLETTE SUR AIN Souvenir Jean CLAPISSON Open 2/3 Hommes', 'U19M'), ('CHALLENGE OXYRIA', 'U19M')):
            self.assertEqual(fd.open_field('1.25', name)[0], sex, name)

    def test_names_of_other_ages_are_left_out(self):
        for name in ('GP DE LA VILLE - U17', 'PRIX DES MASTERS', 'ECOLE DE VELO DE LA VILLE'):
            self.assertIsNone(fd.open_field('1.25', name), name)
        self.assertIsNotNone(fd.open_field('1.25', 'GP DE LA VILLE - Open 3 + U17'))

    def test_event_page(self):
        race = fd.detail(Page(open_page()), URLS['brenne'], NOW)
        self.assertEqual((race['openRace'], race['sex'], race['type'], race['date'], race['officialEventId']),
                         (1, 'U19M', 'Road race', '2027-03-06', 'FR-FFC-4436272001'))
        self.assertIn('Open licence', race['status'])
        self.assertEqual(fd.detail(Page(open_page(code='1.12.5')), URLS['brenne'], NOW)['openRace'], 1)
        self.assertIsNone(fd.detail(Page(open_page(code='1.27.0')), URLS['brenne'], NOW))
        self.assertIsNone(fd.detail(Page(open_page() + '<p>Épreuve annulée</p>'), URLS['brenne'], NOW))


class OpenRaceScan(unittest.TestCase):
    """Whole runs over the real layouts; `due` says whether the weekly recheck of settled pages falls on that day."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.archive = [{**ROW, 'id': 'archive', 'name': 'Unrelated archived race', 'date': '2026-03-01',
                         'enddate': '2026-03-01', 'sourceUrl': PARENT, 'sex': 'M'}]
        self.pages = {PARENT: '\n'.join(CARDS).replace(U19_NAME, OPEN_NAME), URLS['brenne']: open_page(), URLS['boucles']: BODIES['boucles']}

    def scan(self, due=False):
        asked = []

        def get(fetcher, url, previous):
            asked.append(url)
            if url in (CALENDAR, CALENDAR_WJ):
                return {'body': b'{"items": []}'}
            return {'body': self.pages[url].encode(), 'contentType': 'text/html', 'finalUrl': url, 'redirectedHost': False, 'httpStatus': 200}
        args = argparse.Namespace(output=str(self.folder), fixtures=None, limit=0, workers=1)
        with patch.object(run, 'load_races', return_value=self.archive), patch.object(run, 'calendar_seeds', return_value=[PARENT]), \
                patch.object(run, 'linked_source_catalogue', return_value=({}, {})), patch.object(run, 'excel_result_sources', return_value={}), \
                patch.object(run, 'cold_due', return_value=due), patch.object(run.Fetcher, 'get', get), \
                patch.object(run, 'read_calendars', return_value=({}, [])), contextlib.redirect_stdout(io.StringIO()):
            run.run(args)
        read = lambda name: json.loads((self.folder / (name + '.json')).read_text(encoding='utf-8'))
        self.published = {r['name']: r for r in read('overrides')['confirmed2027'].values()}
        self.review = [i for i in read('report')['review'] if i.get('sourceUrl') == URLS['brenne']]
        self.state = read('state')
        return read('status'), asked

    def test_published_and_then_read_weekly(self):
        self.archive.append({**ROW, 'id': 'FR-FFC-old', 'name': OPEN_NAME, 'date': '2026-03-07', 'enddate': '2026-03-07', 'sourceUrl': '', 'sex': 'M'})
        status, asked = self.scan()
        race = self.published[OPEN_NAME]
        self.assertEqual((race['openRace'], race['source2026Id'], len(self.published), self.review), (1, 'FR-FFC-old', 2, []))
        self.assertEqual((status['ffcOpenRaces'], status['ffcOpenRecheckedWeekly']), (1, 0))
        # The calendar still agrees: the page waits for its weekly turn, the race stays and nothing is reported.
        saved = self.published
        status, asked = self.scan()
        self.assertNotIn(URLS['brenne'], asked)
        self.assertIn(URLS['boucles'], asked)
        self.assertEqual((self.published, self.review, status['ffcOpenRaces'], status['ffcOpenRecheckedWeekly'], status['updatedRaces']), (saved, [], 1, 1, 0))
        status, asked = self.scan(due=True)
        self.assertIn(URLS['brenne'], asked)
        self.assertEqual((self.published, self.review), (saved, []))

    def test_a_new_date_in_the_calendar_is_read_the_same_day(self):
        self.scan()
        self.pages[PARENT] = self.pages[PARENT].replace('06/03/2027', '13/03/2027')
        self.pages[URLS['brenne']] = open_page().replace('06/03/2027', '13/03/2027').replace('06 mars 2027', '13 mars 2027')
        _, asked = self.scan()
        self.assertIn(URLS['brenne'], asked)

    def test_a_new_name_keeps_the_race(self):
        self.scan()
        rid = self.published[OPEN_NAME]['id']
        name = 'Classic Coeur de Brenne - Open 1/2/3 H/F'
        self.pages[PARENT] = self.pages[PARENT].replace(OPEN_NAME, name)
        self.pages[URLS['brenne']] = open_page(name, '1.24.1')
        self.scan()
        self.assertEqual((len(self.published), self.published[name]['id'], self.published[name]['sex'], self.review), (2, rid, 'M/Ž', []))
        saved = self.published
        self.scan(due=True)
        self.assertEqual((self.published, self.review), (saved, []))

    def test_an_open_race_never_takes_the_name_of_a_junior_race(self):
        heading = next(h for h in Page(BODIES['boucles']).headings if 'maillet' in h.lower())
        self.pages[PARENT] = '\n'.join(CARDS).replace(U19_NAME, heading)
        self.pages[URLS['brenne']] = open_page(heading)
        status, _ = self.scan()
        self.assertEqual([r.get('openRace') for r in self.published.values()], [None])
        self.assertEqual((status['ffcOpenSharedNames'], self.review), (1, []))
        status, _ = self.scan(due=True)
        self.assertEqual(([r.get('openRace') for r in self.published.values()], status['ffcOpenSharedNames'], self.review), ([None], 1, []))

    def test_pages_settled_as_another_class_are_read_again(self):
        self.pages[URLS['brenne']] = open_page(code='1.27.0')
        self.scan()
        record = self.state['sources'][URLS['brenne']]
        self.assertTrue(scheduling.is_settled(record, run.READER_VERSION))
        self.assertFalse(scheduling.is_settled({**record, 'ffcNonJunior': {**record['ffcNonJunior'], 'code': '1.25.0'}}, run.READER_VERSION))


class OpenRaceIdentity(unittest.TestCase):
    RACE = {'id': 'confirmed-2027-1', 'name': 'Prix de la ville', 'countryCode': 'FR', 'sex': 'M', 'date': '2027-05-02', 'enddate': '2027-05-02'}

    def test_which_race_of_the_same_name_is_another_event(self):
        details = {'officialEventId': 'FR-FFC-7'}
        for change, other in (({'officialEventId': 'FR-FFC-7'}, False), ({'officialEventId': 'FR-FFC-8'}, True), ({'sourceUrl': 'https://club.fr/'}, False),
                              ({'sourceUrl': 'https://competitions.ffc.fr/calendrier/competition/2027/8/prix/'}, True), ({'id': 'uci-2027-5'}, True)):
            self.assertEqual(fd.is_other_event({**self.RACE, **change}, details), other, change)

    def test_nearest_earlier_edition(self):
        races = [{'id': 'a', 'date': '2026-03-01'}, {'id': 'b', 'date': '2026-05-03'}, {'id': 'c', 'date': '2026-08-15'}]
        self.assertEqual([r['id'] for r in fd.nearest_edition(races, '2027-05-02')], ['b'])
        self.assertEqual(fd.nearest_edition([], '2027-05-02'), [])

    def test_a_renamed_junior_race_still_needs_a_person(self):
        race = fd.detail(Page(BODIES['brenne']), URLS['brenne'], NOW)
        renamed = BODIES['brenne'].replace(U19_NAME, 'Other Classic U19')
        self.assertIsNone(dates_only(renamed, 'text/html', race, URLS['brenne']))
        opened = fd.detail(Page(open_page()), URLS['brenne'], NOW)
        self.assertEqual(dates_only(open_page('Other Classic Open'), 'text/html', opened, URLS['brenne'])['fields']['date'], '2027-03-06')
        self.assertNotEqual(identity(race), identity(opened))

    def test_an_open_race_does_not_hide_a_uci_junior_race(self):
        uci = {'countryCode': 'FR', 'name': 'Tour du Morbihan Juniors', 'date': '2027-05-02', 'enddate': '2027-05-02'}
        listed = {**self.RACE, 'name': 'MORBIHAN - Dames Open', 'sex': 'U19W'}
        self.assertTrue(women_race_known(uci, [listed]))
        self.assertFalse(women_race_known(uci, [{**listed, 'openRace': 1, 'officialEventId': 'FR-FFC-7'}]))


if __name__ == '__main__':
    unittest.main()
