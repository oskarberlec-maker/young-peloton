"""V13: fewer FFC eligibility items, KNWU first-day entries of UCI stage races,
and query IDs that became path segments."""
import pinned_season  # noqa: F401  (first: sets the season)
import unittest

import national_calendars as nc
from core import Page
from ffc_categories import junior_code, non_junior_code
from ffc_discovery import detail, non_junior_detail
from transport import gone_redirect, moved_resource
from test_ffc_discovery import NOW
from test_national_calendars import race
from test_reporting import BODIES, URLS
from test_v11 import ELITE

URL = URLS['faun']


class UciClassCodes(unittest.TestCase):
    def test_men_worldtour_u23_and_elite_classes_are_not_junior(self):
        for code, label in (('HIS.2.0', 'UCI WorldTour (Men Elite)'), ('HIS.1.0', 'UCI WorldTour (Men Elite)'),
                            ('UPT.1.0', 'UCI WorldTour (Men Elite)'), ('MU.1.2', 'UCI Men U23'),
                            ('MU 2.2', 'UCI Men U23'), ('ME.2.2', 'UCI Men Elite'), ('ME.1.PRO', 'UCI Men Elite'),
                            ('WE.1.WT', 'UCI Women Elite'), ('WE.2.WWT', 'UCI Women Elite')):
            self.assertEqual(non_junior_code(code), label, code)
            self.assertIsNone(junior_code(code), code)

    def test_unknown_or_junior_uci_classes_stay_in_review(self):
        for code in ('WU.1.1', 'HIS.3.0', 'ME.3.1', 'MJ.1.1', 'WJ.1.1 NCUP', 'UPT.1.1'):
            self.assertIsNone(non_junior_code(code), code)

    def test_nations_cup_suffix_keeps_the_junior_class(self):
        self.assertEqual(junior_code('WJ.1.1 NCUP'), ('U19W', 'Road race'))
        self.assertEqual(junior_code('MJ 2.2 NCUP'), ('U19M', 'Stage race'))
        self.assertIsNone(junior_code('WJ.1.1 NCUP NCUP X'))


class FfcEventHeader(unittest.TestCase):
    def test_heading_with_double_space_is_one_header(self):
        body = ELITE.replace('Faun Drome Classic</h1>', 'Faun  Drome Classic</h1>')
        excluded = non_junior_detail(Page(body), URL)
        self.assertEqual((excluded['name'], excluded['code']), ('Faun Drome Classic', '1.12.1'))
        junior = BODIES['faun'].replace('ME.1.PRO', 'MJ.1.1').replace('Faun Drome Classic</h1>', 'Faun  Drome Classic</h1>')
        self.assertEqual(detail(Page(junior), URL, NOW)['name'], 'Faun Drome Classic')

    def test_overseas_event_is_excluded_but_never_added(self):
        overseas = ELITE.replace('Ardèche', 'Martinique')
        self.assertIn('not a U19 class', non_junior_detail(Page(overseas), URL)['reason'])
        junior = BODIES['faun'].replace('ME.1.PRO', 'MJ.1.1').replace('Ardèche', 'Martinique')
        self.assertIsNone(detail(Page(junior), URL, NOW))

    def test_worldtour_code_is_excluded(self):
        excluded = non_junior_detail(Page(ELITE.replace('1.12.1', 'HIS.2.0')), URL)
        self.assertIn('UCI WorldTour', excluded['reason'])

    def test_one_day_junior_class_over_two_days_is_a_stage_race(self):
        body = (BODIES['faun'].replace('ME.1.PRO', 'WJ.1.1 NCUP').replace('Faun Drome Classic', 'Tour X Femmes')
                .replace('dimanche 28 février 2027', 'Du samedi 27 février 2027 au dimanche 28 février 2027')
                .replace('1 jour', '2 jours'))
        race = detail(Page(body), URL, NOW)
        self.assertEqual((race['sex'], race['type'], race['date'], race['enddate']),
                         ('U19W', 'Stage race', '2027-02-27', '2027-02-28'))


def run_plan(entries, races):
    reader = nc.KNWU()
    return nc.plan({reader.name: {'reader': reader, 'entries': entries, 'pages': 1, 'errors': []}}, races, NOW,
                   __import__('confirmations').edition)


def knwu_entry(name, date, enddate=None):
    return {'eventId': '23495', 'name': name, 'date': date, 'enddate': enddate or date, 'road': True,
            'sexes': {'U19M'}, 'uci': False, 'category': 'Klasse 1/Junioren (M)',
            'sourceUrl': 'https://mijn.knwu.nl/calendar/events/23495', 'calendarUrl': 'https://mijn.knwu.nl/'}


class UciStageRaceDays(unittest.TestCase):
    STAGE = race('uci-2027-80574', 'Acht van Bladel', '2027-06-25', country='NL', sex='U19M', enddate='2027-06-27')

    def test_first_day_of_a_uci_stage_race_agrees(self):
        out = run_plan([knwu_entry('Acht van Bladel', '2027-06-25')], [self.STAGE])
        self.assertEqual((out['verified'], out['proposed'], out['review'], out['newEditions']), ([], [], [], []))
        self.assertEqual(out['stats']['KNWU']['matchedExisting2027'], 1)

    def test_dates_outside_the_uci_range_are_still_evidence(self):
        out = run_plan([knwu_entry('Acht van Bladel', '2027-06-26', '2027-06-28')], [self.STAGE])
        self.assertEqual(out['verified'][0]['fields'], {'date': '2027-06-26', 'enddate': '2027-06-28'})
        self.assertEqual(out['proposed'], [])

    def test_identical_dates_are_verified(self):
        out = run_plan([knwu_entry('Acht van Bladel', '2027-06-25', '2027-06-27')], [self.STAGE])
        self.assertEqual(out['verified'][0]['fields'], {'date': '2027-06-25', 'enddate': '2027-06-27'})


class QueryIdRedirect(unittest.TestCase):
    def test_query_id_as_path_segment_is_the_same_page(self):
        original = 'https://bisiklet.org.tr/takvim/?organization_detail=133'
        final = 'https://bisiklet.org.tr/takvim/133/'
        self.assertTrue(moved_resource(original, final))
        self.assertFalse(gone_redirect(original, final))

    def test_other_id_or_extra_parameters_are_not(self):
        for original, final in (
                ('https://bisiklet.org.tr/takvim/?organization_detail=133', 'https://bisiklet.org.tr/takvim/134/'),
                ('https://example.org/race?id=5&lang=tr', 'https://example.org/race/5'),
                ('https://example.org/race?id=5', 'https://example.org/race/5?x=1'),
                ('https://example.org/race?id=5', 'https://other.example/race/5')):
            self.assertFalse(moved_resource(original, final), original)


if __name__ == '__main__':
    unittest.main()
