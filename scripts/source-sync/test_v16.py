"""V16: Norges Cykleforbund (EQ Timing) calendar with weekly cached event classes."""
import pinned_season  # noqa: F401  (first: sets the season)
import datetime as dt
import json
import unittest

import national_calendars as nc
from confirmations import edition
from test_ffc_discovery import NOW

LIST_URL = nc.NCF().seeds()[0]


def event(eid, name, date, level='Regionritt', sport=64, end=None, org=13):
    return {'Id': eid, 'Name': name, 'Starttime': f'{date}T10:00:00', 'EndTime': f'{end or date}T18:00:00',
            'Date': f'{date}T00:00:00', 'Sport': {'Id': sport, 'Name': 'Landevei'}, 'Organization': {'Id': org},
            'Sportlevel': {'Name': level}, 'Dicipline': {'Name': 'Fellesstart'}, 'City': {'Name': 'Sola'},
            'Signup': {'Cancelled': False}, 'Validated': True}


def record(eid, classes):
    return json.dumps({'UID': eid, 'Navn': 'x', 'Klasser': {
        str(i): {'Navn': n, 'Kjonn': k, 'AlderFom': a, 'AlderTom': b} for i, (n, k, a, b) in enumerate(classes)}})


JUNIORS = [('M Junior', 'm', 17, 18), ('Kjr', 'f', 0, 99), ('M Senior', 'm', 19, 49), ('J6-9', 'f', 0, 99)]
MEN_ONLY = [('Mjr', 'm', 0, 99), ('K15-16', 'f', 15, 16)]
NONE = [('M15-16', 'm', 15, 18), ('Junior', 'n', 0, 99), ('Me', 'm', 0, 99)]


class Fetcher:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url, previous):
        self.calls.append(url)
        if url not in self.pages:
            raise ValueError('HTTP Error 404: Not Found')
        return {'body': self.pages[url].encode(), 'contentType': 'application/json', 'redirectedHost': False}


def detail_url(eid):
    return f'https://live.eqtiming.com/api/Event/{eid}'


class Reader(unittest.TestCase):
    def test_list_keeps_this_seasons_ncf_road_events(self):
        body = json.dumps([event(1, 'Sandnes GP', '2027-04-10'), event(2, 'Old', '2026-04-10'),
                           event(3, 'Other federation', '2027-04-11', org=99), event(4, 'Bane', '2027-04-12', sport=65),
                           event(5, 'Rogaland 3 Dagers', '2027-05-01', level='NCF Ranking', end='2027-05-03')])
        entries, more = nc.NCF().parse(body, LIST_URL)
        self.assertEqual(more, [])
        self.assertEqual([(e['eventId'], e['road']) for e in entries], [('1', True), ('4', False), ('5', True)])
        self.assertEqual((entries[2]['date'], entries[2]['enddate']), ('2027-05-01', '2027-05-03'))
        self.assertEqual(entries[0]['sourceUrl'], detail_url(1))

    def test_junior_classes_by_name_or_age(self):
        reader = nc.NCF()
        entry = {'eventId': '7', 'enddate': '2027-04-10'}
        self.assertEqual(reader.parse_detail(record(7, JUNIORS), entry)['sexes'], {'U19M', 'U19W'})
        self.assertEqual(reader.parse_detail(record(7, MEN_ONLY), entry)['sexes'], {'U19M'})
        self.assertEqual(reader.parse_detail(record(7, NONE), entry)['sexes'], set())
        self.assertIsNone(reader.parse_detail(record(8, JUNIORS), entry))  # another event's record

    def test_tours_and_fitness_rides_are_not_new_races(self):
        reader = nc.NCF()
        self.assertTrue(reader.new_race_class({'category': 'NorgesCup · M Junior'}, 'U19M'))
        for level in ('Turritt', 'Trimritt', 'MasterCup', 'Samling'):
            self.assertFalse(reader.new_race_class({'category': level}, 'U19M'), level)

    def test_norwegian_time_trial_names(self):
        one_day = {'date': '2027-08-21', 'enddate': '2027-08-21'}
        self.assertEqual(nc.race_kind('Ringerike Petit Prix Bakketempo', one_day, False), 'Time trial')
        self.assertEqual(nc.race_kind('Sandnes GP', one_day, False), 'Road race')


class ClassCache(unittest.TestCase):
    def entries(self, n=3):
        body = json.dumps([event(i, f'Ritt {i}', '2027-04-10') for i in range(1, n + 1)])
        return nc.NCF().parse(body, LIST_URL)[0]

    def test_classes_are_read_once_and_reused_for_a_week(self):
        pages = {detail_url(1): record(1, JUNIORS), detail_url(2): record(2, MEN_ONLY), detail_url(3): record(3, NONE)}
        fetcher = Fetcher(pages)
        entries = self.entries()
        cache = nc.fetch_details(fetcher, nc.NCF(), entries, cache={}, today=dt.date(2027, 1, 1))
        self.assertEqual([e['sexes'] for e in entries], [{'U19M', 'U19W'}, {'U19M'}, set()])
        self.assertIn('M Junior', entries[0]['category'])
        fetcher.calls.clear()
        again = self.entries()
        nc.fetch_details(fetcher, nc.NCF(), again, cache=cache, today=dt.date(2027, 1, 6))
        self.assertEqual(fetcher.calls, [])
        self.assertEqual(again[1]['sexes'], {'U19M'})
        nc.fetch_details(fetcher, nc.NCF(), self.entries(), cache=cache, today=dt.date(2027, 1, 8))
        self.assertEqual(len(fetcher.calls), 3)

    def test_unknown_classes_carry_no_sex_and_reads_are_bounded(self):
        entries = self.entries(nc.MAX_DETAILS_PER_READER + 5)
        fetcher = Fetcher({})
        cache = nc.fetch_details(fetcher, nc.NCF(), entries, cache={}, today=dt.date(2027, 1, 1))
        self.assertEqual(len(fetcher.calls), nc.MAX_DETAILS_PER_READER)
        self.assertEqual(cache, {})
        self.assertTrue(all(e['sexes'] == set() for e in entries))

    def test_failed_calendar_keeps_the_cache(self):
        cache = {'1': {'sexes': ['U19M'], 'classes': ['Mjr'], 'checkedOn': '2027-01-01'}}
        self.assertEqual(nc.fetch_details(Fetcher({}), nc.NCF(), [], cache=cache, today=dt.date(2027, 1, 2)), cache)


class Planning(unittest.TestCase):
    def test_known_2026_race_gets_its_2027_edition(self):
        known = {'id': 'NO-EQ-80572-1234570', 'name': 'REPSOL mila 2026', 'date': '2026-04-12', 'enddate': '2026-04-12',
                 'countryCode': 'NO', 'country': 'Norveška', 'sex': 'M', 'type': 'Road race', 'place': 'Randaberg',
                 'confirmation': 'U19 confirmed', 'status': '', 'sourceUrl': detail_url(80572), 'proofUrl': '',
                 'resultUrl': '', 'bucket': 'confirmed', 'state': 'active', 'duplicate': 0, 'lat': None, 'lon': None,
                 'precision': '', 'region': '', 'roadUnconfirmed': 0}
        reader = nc.NCF()
        entries = reader.parse(json.dumps([event(90001, 'REPSOL mila 2027', '2027-04-11', level='Turritt')]), LIST_URL)[0]
        nc.fetch_details(Fetcher({detail_url(90001): record(90001, MEN_ONLY)}), reader, entries, cache={},
                         today=dt.date(2027, 1, 1))
        out = nc.plan({reader.name: {'reader': reader, 'entries': entries, 'pages': 1, 'errors': []}}, [known], NOW, edition)
        self.assertEqual(len(out['newEditions']), 1)
        new = out['newEditions'][0]['newEdition']
        self.assertEqual((new['date'], new['source2026Id'], new['officialEventId']), ('2027-04-11', known['id'], 'NO-NCF-90001'))


if __name__ == '__main__':
    unittest.main()
