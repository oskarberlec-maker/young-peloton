import pinned_season  # noqa: F401  (first: sets the season)
import json
from pathlib import Path
import tempfile
import unittest
from scan_archive import append_scan


class ScanArchiveTest(unittest.TestCase):
    def test_preserves_multiple_daily_runs_and_deduplicates_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            first = {'lastRunAt': '2026-11-13T05:00:00Z', 'updatedRaces': 0}
            (root / 'scans.json').write_text(json.dumps({'schemaVersion': 1, 'runs': [first]}))
            second = {'lastRunAt': '2026-11-13T15:00:00Z', 'updatedRaces': 1, 'review': ['large']}
            path = append_scan(root, second, 'owner/repo')
            append_scan(root, second, 'owner/repo')
            result = json.loads((root / 'scans.json').read_text())['runs']
            self.assertEqual(len(result), 2)
            self.assertEqual(result[0]['updatedRaces'], 1)
            self.assertEqual(result[1]['updatedRaces'], 0)
            self.assertNotIn('review', result[0])
            self.assertEqual(path, 'scans/20261113150000.json')
            self.assertTrue(result[0]['reportUrl'].endswith(path))

    def test_archive_keeps_counts_and_small_breakdowns_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            old = {'lastRunAt': '2026-11-13T05:00:00Z', 'errors': 2, 'movedSourcesList': [{'sourceUrl': 'x'}] * 50,
                   'reportUrl': 'https://raw.githubusercontent.com/owner/repo/abc/report.json'}
            (root / 'scans.json').write_text(json.dumps({'schemaVersion': 1, 'runs': [old]}))
            new = {'lastRunAt': '2026-11-14T05:00:00Z', 'errors': 1, 'complete': True, 'readerVersion': 11,
                   'reviewCategories': {'timeout': 1}, 'topErrorHosts': [{'host': 'a.example', 'count': 1}],
                   'importantUnresolvedSources': [{'sourceUrl': 'y'}] * 20, 'countryCoverage': [{'countryCode': 'SI'}],
                   'nationalCalendars': {'FCI': {'pages': 18}}}
            append_scan(root, new, 'owner/repo')
            latest, previous = json.loads((root / 'scans.json').read_text())['runs']
            self.assertEqual(latest['reviewCategories'], {'timeout': 1})
            self.assertEqual(latest['topErrorHosts'], [{'host': 'a.example', 'count': 1}])
            self.assertEqual((latest['errors'], latest['complete'], latest['readerVersion']), (1, True, 11))
            for key in ('importantUnresolvedSources', 'countryCoverage', 'nationalCalendars'):
                self.assertNotIn(key, latest)
            self.assertNotIn('movedSourcesList', previous)
            self.assertEqual(previous['reportUrl'], old['reportUrl'])
