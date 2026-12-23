"""The reader moves to the next season by itself on 1 November."""
import pinned_season  # noqa: F401  (first: sets the season)
import datetime as dt
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

import season

HERE = Path(__file__).resolve().parent
# Names of the first season that stay in the stored files (see season.py).
STORED = re.compile(r"\w*[a-zA-Z]_?2027\w*|FIRST_YEAR = 2027|uci-2027\.ts")


class Season(unittest.TestCase):
    def test_switch_on_the_first_of_november(self):
        for day, year in (('2026-12-21', 2027), ('2027-10-31', 2027), ('2027-11-01', 2028), ('2027-12-31', 2028),
                          ('2028-01-01', 2028), ('2028-10-31', 2028), ('2028-11-01', 2029), ('2026-05-01', 2027)):
            self.assertEqual(season.season_year(dt.date.fromisoformat(day)), year, day)

    def test_a_state_of_the_same_season_is_carried_whole(self):
        old = {'sources': {'a': {}}, 'nationalCalendars': {}}  # written before the season was stored
        self.assertIs(season.carried_state(old), old)
        self.assertEqual(season.carried_state({'season': 2026, 'sources': {'a': {}}, 'goneSources': {'b': 1}}),
                         {'sources': {}, 'goneSources': {'b': 1}})

    def test_every_test_is_pinned_to_the_season_of_its_pages(self):
        """The daily workflow runs the tests first: one that follows the calendar would stop the reader in November."""
        for path in HERE.glob('test_*.py'):
            imports = [line for line in path.read_text(encoding='utf-8').splitlines() if re.match(r'(?:import|from) ', line)]
            self.assertTrue(imports[0].startswith('import pinned_season'), path.name)

    def test_no_reader_names_a_season(self):
        """Only comments, notes on one-off corrections and stored names may say 2027."""
        import io
        import tokenize
        for path in sorted(HERE.glob('*.py')):
            if path.name.startswith('test_') or path.name in ('pinned_season.py', 'season_2028.py'):
                continue
            tokens = list(tokenize.generate_tokens(io.StringIO(path.read_text(encoding='utf-8')).readline))
            previous = tokenize.NEWLINE
            for token in tokens:
                docstring = token.type == tokenize.STRING and previous in (tokenize.NEWLINE, tokenize.INDENT, tokenize.NL)
                if token.type not in (tokenize.COMMENT,) and not docstring:
                    text = STORED.sub('', token.string) if token.type != tokenize.NAME else ''
                    if path.name != 'season.py':
                        self.assertNotRegex(text, r'(?<!\d)202[78](?!\d)', f'{path.name}:{token.start[0]}')
                previous = token.type

    def test_the_website_switches_with_the_reader(self):
        site = (HERE.parents[1] / 'src/lib/season.ts').read_text(encoding='utf-8')
        self.assertIn(f'now.getUTCMonth() >= {season.SWITCH_MONTH - 1} ', site)
        self.assertIn(f'ARCHIVE_SEASON = {season.ARCHIVE_YEAR};', site)
        self.assertIn(f'FIRST_SEASON = {season.FIRST_YEAR};', site)

    def test_the_reader_one_season_later(self):
        result = subprocess.run([sys.executable, '-m', 'unittest', 'season_2028'], cwd=HERE, capture_output=True, text=True,
                                env={**os.environ, 'YP_SEASON': '2028', 'PYTHONUTF8': '1'}, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])
        self.assertRegex(result.stderr, r'Ran [1-9]\d* tests')


if __name__ == '__main__':
    unittest.main()
