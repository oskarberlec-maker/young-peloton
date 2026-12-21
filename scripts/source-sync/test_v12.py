"""V12: dead and failing sources leave the daily review, decided conflicts stay quiet."""
import pinned_season  # noqa: F401  (first: sets the season)
import argparse
import contextlib
import datetime as dt
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import run
from confirmations import CALENDAR
from core import canonical
from relevance import prune
from notify import build_digest
from reporting import apply_decisions, review_delta
from scheduling import update_failure_streak, failing_weekly, failing_due, permanent_failure
from transport import gone_redirect, moved_resource
from test_ffc_discovery import PARENT

TODAY = dt.date(2026, 12, 10)


class Redirects(unittest.TestCase):
    def test_page_moved_under_a_new_prefix_keeps_its_slug(self):
        self.assertTrue(moved_resource(
            'https://www.mieres.es/evento/vuelta-ciclista-a-la-montana-central-de-asturias-junior-2026/',
            'https://www.mieres.es/eventos/-/calendarsuite/event/vuelta-ciclista-a-la-montana-central-de-asturias-junior-2026/'))
        self.assertFalse(moved_resource('https://example.org/race/info', 'https://example.org/a/b/info'))

    def test_home_landing_and_error_pages_mean_the_source_is_gone(self):
        for original, final in (
                ('https://velo.ffc.fr/courses/tour-du-leman-juniors-u19/', 'https://competitions.ffc.fr/calendrier/'),
                ('https://members.federciclismo.it/race/detail/180083/', 'https://members.federciclismo.it/'),
                ('https://competitions.ffc.fr/calendrier/competition/2027/C1/x/', 'https://competitions.ffc.fr/errors/404/?404%3Bx')):
            self.assertTrue(gone_redirect(original, final), original)
        for original, final in (
                ('https://hri.is/vidburdur/585', 'https://hri.is/keppni/671'),
                ('https://example.org/race/1', 'https://other.example/race/2'),
                ('https://example.org/race/1', 'https://example.org/race/1/results')):
            self.assertFalse(gone_redirect(original, final), original)

    def test_prijavim_language_switcher_is_the_page_itself(self):
        page = '/calendar/checkings/6570/solsko-drzavno-prvenstvo-v-voznji-na-cas-2026-2027'
        for lang in ('sl', 'hr', 'en'):
            self.assertEqual(canonical(f'https://prijavim.se/common/languages/?lang={lang}&page={page}'),
                             'https://prijavim.se' + page)
        self.assertEqual(canonical('https://prijavim.se/common/languages/?lang=en&page=//evil.example/x'),
                         'https://prijavim.se/common/languages/?lang=en&page=//evil.example/x')


class FailureStreaks(unittest.TestCase):
    def step(self, record, previous, day):
        update_failure_streak(record, previous, day)
        return record

    def test_consecutive_days_are_counted_once_per_day(self):
        failed = {'status': 'error', 'httpStatus': 404, 'error': 'HTTP Error 404: Not Found'}
        first = self.step(dict(failed), {}, TODAY)
        again = self.step(dict(failed), first, TODAY)
        third = self.step(dict(failed), self.step(dict(failed), again, TODAY + dt.timedelta(1)), TODAY + dt.timedelta(2))
        self.assertEqual((first['failureDays'], again['failureDays'], third['failureDays'], third['goneDays']), (1, 1, 3, 3))
        self.assertEqual(third['failingSince'], TODAY.isoformat())
        self.assertTrue(failing_weekly(third))

    def test_success_resets_and_timeouts_are_not_gone(self):
        timeout = self.step({'status': 'error', 'error': '<urlopen error timed out>'}, {}, TODAY)
        self.assertNotIn('goneDays', timeout)
        self.assertFalse(permanent_failure(timeout))
        ok = self.step({'status': 'ok', **{k: timeout[k] for k in ('failureDays', 'failingSince')}}, timeout, TODAY)
        self.assertNotIn('failureDays', ok)
        deferred = self.step({'status': 'deferred', 'failureDays': 2}, {}, TODAY)
        self.assertEqual(deferred['failureDays'], 2)

    def test_unknown_domain_and_gone_redirect_are_permanent(self):
        self.assertTrue(permanent_failure({'status': 'error', 'error': '[Errno -2] Name or service not known'}))
        self.assertTrue(permanent_failure({'status': 'ok', 'goneRedirect': True}))
        self.assertFalse(permanent_failure({'status': 'error', 'error': 'certificate has expired'}))

    def test_weekly_retry_counts_from_the_last_attempt(self):
        url = 'https://example.org/x'
        recent = {'lastAttemptAt': (TODAY - dt.timedelta(2)).isoformat() + 'T04:00:00Z'}
        old = {'lastAttemptAt': (TODAY - dt.timedelta(7)).isoformat() + 'T04:00:00Z'}
        self.assertTrue(failing_due(url, old, TODAY))
        due_days = sum(failing_due(url, recent, TODAY + dt.timedelta(d)) for d in range(5))
        self.assertLessEqual(due_days, 1)

    def test_gone_sources_are_pruned_unless_they_matter_for_2027(self):
        dead, dead_2027 = 'https://example.org/race/1', 'https://example.org/2027/race/2'
        registry = {u: {'races': set(), 'primary': set(), 'secondary': set()} for u in (dead, dead_2027)}
        result = prune(registry, {}, {}, gone={dead: {}, dead_2027: {}})
        self.assertEqual(list(registry), [dead_2027])
        self.assertEqual(result['byReason'], {'gone': 1})


class Decisions(unittest.TestCase):
    CONFLICT = {'sourceUrl': 'https://ffc.example/penn-ar-bed', 'category': 'date_conflict',
                'evidence': [{'sourceUrl': 'a', 'fields': {'date': '2027-04-17', 'enddate': '2027-04-18'}},
                             {'sourceUrl': 'b', 'fields': {'date': '2027-04-24', 'enddate': '2027-04-25'}}]}
    DECISION = {'sourceUrl': 'https://ffc.example/penn-ar-bed', 'category': 'date_conflict',
                'evidence': ['2027-04-17/2027-04-18', '2027-04-24/2027-04-25'], 'decision': 'keep UCI dates'}

    def test_decided_conflict_is_acknowledged(self):
        open_items, acknowledged = apply_decisions([self.CONFLICT, {'sourceUrl': 'x', 'category': 'timeout'}], [self.DECISION])
        self.assertEqual([item['sourceUrl'] for item in open_items], ['x'])
        self.assertEqual(acknowledged[0]['decision'], 'keep UCI dates')

    def test_new_evidence_reopens_a_decided_conflict(self):
        changed = json.loads(json.dumps(self.CONFLICT))
        changed['evidence'][0]['fields']['date'] = '2027-04-16'
        open_items, acknowledged = apply_decisions([changed], [self.DECISION])
        self.assertEqual((len(open_items), acknowledged), (1, []))
        self.assertEqual(open_items[0]['decisionOutdated'], 'keep UCI dates')

    def test_a_decided_organiser_page_returns_when_its_2027_dates_change(self):
        decision = {'sourceUrl': 'https://club.example/', 'category': 'needs_reader_2027', 'decision': 'charity ride only'}
        item = {'sourceUrl': 'https://club.example/', 'category': 'needs_reader_2027', 'dates2027': ['29 mei 2027']}
        baselines = {}
        self.assertEqual(apply_decisions([item], [decision], baselines)[0], [])
        self.assertEqual(baselines, {'needs_reader_2027 https://club.example/': ['29 mei 2027']})
        self.assertEqual(apply_decisions([item], [decision], baselines)[0], [])
        changed = {**item, 'dates2027': ['12 juni 2027', '29 mei 2027']}
        open_items, acknowledged = apply_decisions([changed], [decision], baselines)
        self.assertEqual((open_items[0]['decisionOutdated'], open_items[0]['datesAtDecision'], acknowledged),
                         ('charity ride only', ['29 mei 2027'], []))
        # Without a baseline store (older callers) a decision stays as it was.
        self.assertEqual(apply_decisions([changed], [decision])[0], [])
        # A decision that says every date there is unrelated holds whatever they become.
        self.assertEqual(apply_decisions([changed], [{**decision, 'anyDates': True}], baselines)[0], [])

    def test_page_date_strings_ignore_other_events(self):
        from core import Page
        from federation_calendar import year_date_strings
        page = Page('<p>Wedstrijden 11 juni 2027 en 2027-06-15</p><h3>Other events</h3><p>4 March 2027</p>')
        self.assertEqual(year_date_strings(page, 2027), ['11 juni 2027', '2027-06-15'])

    def test_delta_against_the_previous_run(self):
        previous = [{'sourceUrl': 'a', 'category': 'timeout'}, {'sourceUrl': 'b', 'category': 'redirected'}]
        current = [{'sourceUrl': 'a', 'category': 'timeout'}, {'sourceUrl': 'c', 'category': 'needs_reader_2027'},
                   {'sourceUrl': 'd', 'category': 'deferred_host', 'deferred': True}]
        new, resolved = review_delta(current, previous)
        self.assertEqual(([item['sourceUrl'] for item in new], resolved), (['c'], 1))


class Digest(unittest.TestCase):
    def test_quiet_run_is_not_noteworthy_and_new_races_are(self):
        report = {'startedAt': 'T1', 'lastRunAt': '2026-12-10T05:00:00Z', 'needsReview': 3, 'newReviewItems': []}
        self.assertFalse(build_digest(report, {'changes': [{'at': 'T0', 'raceId': 'x', 'before': None}]})[1])
        added = {'at': 'T1', 'raceId': 'confirmed-2027-1', 'before': None, 'adapter': 'national-calendar-fci-v1',
                 'after': {'name': 'Coppa X', 'date': '2027-03-01', 'countryCode': 'IT'}}
        text, noteworthy = build_digest({**report, 'nationalCalendars': {'KNWU': {'approvedSinceLastRun': 4}}},
                                        {'changes': [added]})
        self.assertTrue(noteworthy)
        self.assertIn('Coppa X', text)
        self.assertIn('KNWU 4', text)


class Pipeline(unittest.TestCase):
    """A 404 source on its third consecutive failed day leaves review and monitoring."""
    DEAD = 'https://dead.example/race/1'

    def scan(self, folder, previous_state=None):
        races = [{'id': 'inventory', 'name': 'Unrelated', 'date': '2026-01-01', 'enddate': '2026-01-01',
                  'countryCode': 'FR', 'sex': 'M', 'sourceUrl': PARENT},
                 {'id': 'dead', 'name': 'Dead race', 'date': '2026-05-01', 'enddate': '2026-05-01',
                  'countryCode': 'SI', 'sex': 'M', 'sourceUrl': self.DEAD}]
        if previous_state:
            (Path(folder) / 'state.json').write_text(json.dumps(previous_state))

        def get(fetcher, url, prev):
            if url == CALENDAR:
                return {'body': b'{"items":[]}'}
            if url == self.DEAD:
                raise urllib.error.HTTPError(url, 404, 'Not Found', {}, None)
            return {'body': b'<html></html>', 'contentType': 'text/html', 'finalUrl': url,
                    'redirectedHost': False, 'httpStatus': 200}
        with patch.object(run, 'load_races', return_value=races), \
             patch.object(run, 'calendar_seeds', return_value=[]), \
             patch.object(run, 'linked_source_catalogue', return_value=({}, {})), \
             patch.object(run, 'excel_result_sources', return_value={}), \
             patch.object(run.Fetcher, 'get', get), contextlib.redirect_stdout(io.StringIO()):
            run.run(argparse.Namespace(output=folder, fixtures=None, limit=0, workers=1))
        return (json.loads((Path(folder) / 'report.json').read_text(encoding='utf-8')),
                json.loads((Path(folder) / 'state.json').read_text(encoding='utf-8')))

    def test_dead_source_is_reported_daily_then_once_then_dropped(self):
        with tempfile.TemporaryDirectory() as folder:
            report, state = self.scan(folder)
            self.assertIn(self.DEAD, [item['sourceUrl'] for item in report['review']])
            self.assertEqual(state['sources'][self.DEAD]['failureDays'], 1)
            # Two earlier failed days, the last one yesterday.
            record = dict(state['sources'][self.DEAD], failureDays=2, goneDays=2,
                          lastFailureDay=(dt.date.today() - dt.timedelta(1)).isoformat())
            report, state = self.scan(folder, {**state, 'sources': {**state['sources'], self.DEAD: record}})
            self.assertNotIn(self.DEAD, [item['sourceUrl'] for item in report['review']])
            self.assertEqual([(i['sourceUrl'], i['removedAfterThisRun']) for i in report['persistentFailures']],
                             [(self.DEAD, True)])
            self.assertIn(self.DEAD, state['goneSources'])
            report, state = self.scan(folder, state)
            self.assertNotIn(self.DEAD, state['sources'])
            self.assertEqual(report['sourceCleanup']['byReason'].get('gone'), 1)


class WithdrawnFfcPages(unittest.TestCase):
    URL = 'https://competitions.ffc.fr/calendrier/competition/2027/C4270041004/la-cyclo-sport-vesoul-test-chronometre/'

    def test_a_gone_unlinked_ffc_page_is_no_longer_protected(self):
        from relevance import protected, prune
        gone = {'goneDays': 7, 'goneRedirect': True, 'observations': {}, 'ffcDetail': None}
        self.assertFalse(protected(self.URL, {'races': set()}, gone, {}, {}, set()))
        # Still protected: linked to a race, gave evidence, still discovered, or not gone.
        self.assertTrue(protected(self.URL, {'races': {'FR-1'}}, gone, {}, {}, set()))
        self.assertTrue(protected(self.URL, {'races': set()}, {**gone, 'had2027Evidence': True}, {}, {}, set()))
        self.assertTrue(protected(self.URL, {'races': set()}, gone, {}, {self.URL: {}}, set()))
        self.assertTrue(protected(self.URL, {'races': set()}, {}, {}, {}, set()))
        registry = {self.URL: {'races': set(), 'primary': set(), 'secondary': set()}}
        prune(registry, {self.URL: gone}, {}, gone={self.URL: {}})
        self.assertEqual(registry, {})


if __name__ == '__main__':
    unittest.main()
