"""The reader one season later. Run by test_season.py with YP_SEASON=2028 in its own process.

It must keep the finished 2027 season as published and continue its races.
"""
import argparse
import contextlib
import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import national_calendars as nc
import run
import season
from confirmations import edition, identity
from relevance import irrelevant_reason, prune
from test_national_calendars import FCI_PAGE, entry, race, run_plan
from uci_discovery import calendar_entries

NOW = '2027-11-02T00:00:00Z'


def published(original, date, rid, **changes):
    """A 2027 race as the reader published it a year ago."""
    return {**original, 'date': date, 'enddate': date, 'id': rid, 'source2026Id': original['id'], **changes}


class NextSeason(unittest.TestCase):
    def setUp(self):
        self.assertEqual(season.YEAR, 2028, 'run through test_season.py')
        self.old = race('IT-1', '59° COPPA BELRICETTO', '2026-03-01')
        self.last = published(self.old, '2027-02-28', 'confirmed-2027-' + 'a' * 20, name='60° COPPA BELRICETTO')

    def test_new_edition_continues_the_race_of_last_season(self):
        races = season.latest_editions([self.old, self.last], identity)
        self.assertEqual([r['id'] for r in races], [self.last['id']])
        out = run_plan([entry('61° COPPA BELRICETTO', '2028-02-27')], races)
        self.assertEqual(out['review'], [])
        new = out['newEditions'][0]['newEdition']
        self.assertTrue(new['id'].startswith('confirmed-2028-'))
        self.assertEqual((new['date'], new['name'], new['source2026Id']), ('2028-02-27', '61° COPPA BELRICETTO', self.last['id']))
        self.assertIn('2028', new['status'])
        self.assertNotIn('2027', new['status'])

    def test_a_race_that_skipped_a_season_is_found_again(self):
        out = run_plan([entry('61° COPPA BELRICETTO', '2028-02-27')], season.latest_editions([self.old], identity))
        self.assertEqual(out['newEditions'][0]['newEdition']['source2026Id'], 'IT-1')

    def test_last_years_dates_never_enter_the_new_season(self):
        out = run_plan([entry('60° COPPA BELRICETTO', '2027-02-28'), entry('GP NUOVO JUNIORES', '2027-05-01', eid='2')],
                       season.latest_editions([self.old, self.last], identity))
        self.assertEqual((out['newEditions'], out['proposed'], out['verified']), ([], [], []))

    def test_a_race_first_seen_last_season_has_no_older_edition(self):
        first = published(self.old, '2027-02-28', 'confirmed-2027-' + 'b' * 20, source2026Id='')
        self.assertEqual(edition(first, {'date': '2028-02-27', 'enddate': '2028-02-27'}, 'https://x.example/', NOW)['source2026Id'], first['id'])

    def test_a_federation_still_showing_last_season_has_not_published_yet(self):
        reader = nc.FCI()
        fetcher = Mock()
        fetcher.get.return_value = {'body': FCI_PAGE.replace('/ricerca-gare/?pagina', '/x').encode(), 'redirectedHost': False}
        reader.seeds = lambda: ['https://www.federciclismo.it/ricerca-gare/?site=strada_it&mese=03&anno2=2028']
        results, review = nc.read_calendars(fetcher, [reader])
        self.assertEqual((results['FCI']['entries'], results['FCI']['unpublished'], review), ([], True, []))

    def test_belgian_calendar_moves_to_the_sheet_its_page_names(self):
        reader, sheet = nc.BelgianCycling(), 'N' * 44
        page = f'<div class="calendar" data-type="calendar" data-discipline="weg" data-id="{sheet}"></div>'
        row = {'date': '2028-04-02', 'name': 'Junior Ronde', 'event_id': 'E1', 'category_cyclist': 'Mannen Junioren',
               'category_competition': 'Interclub 1.14', 'discipline': 'WEG', 'location': 'Gent'}
        pages = {reader.seeds()[0]: '[]', reader.PAGE: page, reader.feed(sheet): json.dumps([row])}
        fetcher = Mock()
        fetcher.get.side_effect = lambda url, *a, **k: {'body': pages[url].encode(), 'redirectedHost': False}
        results, review = nc.read_calendars(fetcher, [reader])
        self.assertEqual([(e['name'], e['date']) for e in results['Belgian Cycling']['entries']], [('Junior Ronde', '2028-04-02')])
        self.assertEqual((results['Belgian Cycling']['unpublished'], review), (False, []))
        pages[reader.feed(sheet)] = '[]'  # the new sheet is still empty: not published, no error
        results, review = nc.read_calendars(fetcher, [reader])
        self.assertEqual((results['Belgian Cycling']['unpublished'], review), (True, []))

    def test_uci_calendar_of_the_new_season_only(self):
        def item(year):
            return {'name': 'GP Junior', 'continentCode': 'EUR', 'countryCode': 'ITA', 'country': 'Italy', 'venue': 'Roma',
                    'dates': f'1 May {year}', 'detailsLink': {'url': f'/competition-details/{year}/ROA/9{year}'}}
        text = json.dumps(calendar_entries({'items': [{'items': [{'items': [item(2027)]}]}]}))
        self.assertNotIn('uci-2027', text)

    def test_pages_of_the_finished_season_are_no_longer_read(self):
        self.assertTrue(irrelevant_reason('https://competitions.ffc.fr/calendrier/competition/2027/4169005001/les-3-cols/'))
        self.assertIsNone(irrelevant_reason('https://competitions.ffc.fr/calendrier/competition/2028/4169005001/les-3-cols/'))
        self.assertTrue(irrelevant_reason('https://www.uci.org/competition-details/2027/ROA/80554'))
        registry = {'https://a.example/results/2027': {'races': {'old'}}, 'https://a.example/results/2028': {'races': {'new'}}}
        prune(registry, {}, {'old': '2027-05-01', 'new': '2028-05-01'}, discovered={})
        self.assertEqual(set(registry), {'https://a.example/results/2028'})

    def test_every_calendar_address_asks_for_the_new_season(self):
        for reader in nc.READERS:
            for url in reader.seeds():
                self.assertNotRegex(url, r'(?<!\d)2027(?!\d)(?!-12-31)', reader.name)

    def test_first_run_of_the_season(self):
        """The finished season stays exactly as published; the new one starts next to it."""
        parked = {**race('IT-5', 'COPPA CHIUSA', '2026-05-03'), 'sourceUrl': 'https://closed.example/tour'}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            overlay = {'schemaVersion': 1, 'races': {'IT-9': {'fields': {'place': 'Roma'}}}, 'confirmed2027': {self.last['id']: self.last}}
            (out / 'overrides.json').write_text(json.dumps(overlay))
            (out / 'state.json').write_text(json.dumps({
                'schemaVersion': 1, 'sources': {'https://example.org/tour': {'status': 'ok', 'had2027Evidence': True}},
                'nationalCalendars': {'FCI': {'entries': 500, 'pendingEventIds': ['1']}},
                'hostBlocks': {'closed.example': {'days': 4, 'lastProbeAt': dt.date.today().isoformat()}}}))
            fetcher = Mock(requests=0, retries=0, blocked={}, cooldowns={})
            fetcher.get.side_effect = lambda url, *a, **k: {'body': b'<h1>Page</h1>', 'contentType': 'text/html', 'finalUrl': url,
                                                            'redirectedHost': False, 'httpStatus': 200}
            calendars = {'FCI': {'reader': nc.FCI(), 'pages': 1, 'errors': [], 'entries': [entry('61° COPPA BELRICETTO', '2028-02-27')]}}
            seen = {}

            def read(_, previous=None):
                seen['previous'] = previous
                return calendars, []
            args = argparse.Namespace(output=str(out), fixtures=None, limit=0, workers=1, full=False)
            with contextlib.ExitStack() as stack:
                for name, value in {'load_races': [self.old, parked], 'linked_source_catalogue': ({}, {}), 'excel_result_sources': {},
                                    'Fetcher': fetcher, 'calendar_entries': []}.items():
                    stack.enter_context(patch.object(run, name, return_value=value))
                stack.enter_context(patch.object(run, 'read_calendars', side_effect=read))
                stack.enter_context(patch.object(run, 'fetch_details', return_value=0))
                stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                run.run(args)
                first = {name: json.loads((out / f'{name}.json').read_text()) for name in ('overrides', 'status', 'state')}
                run.run(args)
                second = json.loads((out / 'overrides.json').read_text())
            self.assertEqual(first['overrides']['confirmed2027'], overlay['confirmed2027'])
            self.assertEqual(first['overrides']['races'], overlay['races'])
            added = list(first['overrides']['confirmed2028'].values())
            self.assertEqual([(r['date'], r['source2026Id']) for r in added], [('2028-02-27', self.last['id'])])
            self.assertEqual(first['status']['targetYear'], 2028)
            self.assertEqual(first['state']['season'], 2028)
            self.assertEqual(seen['previous']['FCI']['entries'], 1)  # the second run compares with the first one,
            self.assertNotIn('https://example.org/tour', first['state']['sources'])  # not with last season
            self.assertEqual(first['state']['hostBlocks']['closed.example']['days'], 4)  # still not asked every day
            self.assertEqual({k: v for k, v in second.items() if k.startswith('confirmed')},
                             {k: v for k, v in first['overrides'].items() if k.startswith('confirmed')})


if __name__ == '__main__':
    unittest.main()
